# Déploiement sur une VM Azure (Azure for Students)

Fournisseur choisi : **Azure for Students**. Il donne 100 $ de crédits valables 12 mois, **sans carte bancaire**, avec l'adresse e-mail de l'université.
Temps total : environ 1 heure, dont 15 minutes de téléchargement des modèles.

## Étape 0 : créer le compte (une seule fois)

1. Aller sur **https://azure.microsoft.com/fr-fr/free/students**, puis « Commencer gratuitement ».
2. Se connecter avec l'adresse **@etu.univ-amu.fr** et valider le code reçu par e-mail.
3. Vérifier sur **https://portal.azure.com** que l'abonnement « Azure for Students » apparaît.

## Étape 1 : créer la VM (portail Azure)

**Machines virtuelles → Créer → Machine virtuelle Azure** (en anglais : *Virtual machines → Create → Azure virtual machine*).

| Champ | Valeur |
|---|---|
| Abonnement | Azure for Students |
| Groupe de ressources | nouveau : `chatbot-cinema-rg` |
| Nom | `chatbot-cinema-vm` |
| Région | **(Europe) France Central** ou **West Europe**. Si la région est refusée, prendre celle que le portail propose. |
| Image | **Ubuntu Server 24.04 LTS – x64 Gen2** |
| Taille | **B2as_v2** ou **B2s_v2** : 2 vCPU, **8 Go de RAM** (cliquer sur « Voir toutes les tailles ») |
| Authentification | **Clé publique SSH**, utilisateur `azureuser`, « Générer une nouvelle paire de clés » |
| Ports d'entrée publics | SSH (22) |
| Disque du système d'exploitation | **SSD Standard**, 30 Go |

Puis **Vérifier + créer → Créer**, et **télécharger la clé privée** (`.pem`) quand le portail la propose. Elle n'est proposée qu'une seule fois.

> Pourquoi 8 Go ? Le modèle `qwen2.5:3b`, le modèle d'embeddings, PostgreSQL et les deux applications utilisent environ 4 Go. Les VM gratuites de l'offre (B1s, B2pts v2, B2ats v2) n'ont que 1 Go : c'est trop peu.

### Ouvrir les ports de l'application

VM → **Réseau** (*Networking*) → **Créer une règle de port → Règle de port entrant** :

| Nom | Port | Protocole | Priorité |
|---|---|---|---|
| `streamlit` | 8501 | TCP | 310 |
| `fastapi` | 8000 | TCP | 320 |

Contrairement à Oracle, l'image Ubuntu d'Azure ne bloque pas ces ports : il n'y a rien à faire dans `iptables`.

### Se connecter

L'adresse IP publique se trouve sur la page « Vue d'ensemble » de la VM.

```bash
chmod 400 ~/Downloads/chatbot-cinema-vm_key.pem
ssh -i ~/Downloads/chatbot-cinema-vm_key.pem azureuser@IP_PUBLIQUE
```

## Étape 2 : installer Docker (sur la VM)

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker azureuser      # puis se déconnecter (exit) et se reconnecter
```

## Étape 3 : récupérer le code (sur la VM)

La VM a besoin d'une clé pour **lire** le dépôt Etulab : c'est une « deploy key », en lecture seule.

```bash
ssh-keygen -t ed25519 -f ~/.ssh/etulab -N ""
cat ~/.ssh/etulab.pub
```

Sur Etulab : **Settings → Repository → Deploy keys → Add new key**. Coller la clé, laisser « Grant write permissions » **décoché**, puis valider.

```bash
printf "Host etulab.univ-amu.fr\n  IdentityFile ~/.ssh/etulab\n" >> ~/.ssh/config
git clone git@etulab.univ-amu.fr:c23028683/chatbot-cinema.git ~/chatbot-cinema
cd ~/chatbot-cinema
```

## Étape 4 : configurer et lancer (sur la VM)

```bash
cp .env.example .env
sed -i "s/change_moi/$(openssl rand -hex 16)/" .env   # mot de passe PostgreSQL aléatoire
docker compose up -d --build
```

Le premier lancement télécharge les modèles (2,2 Go). Pour suivre l'avancement :

```bash
docker compose logs -f ollama-pull backend
```

C'est prêt quand le backend affiche `Ingestion terminée : 40 chunks indexés`. Tester :
- `http://IP_PUBLIQUE:8000/health` doit afficher `{"status":"ok"}` ;
- `http://IP_PUBLIQUE:8501` doit afficher l'interface.

Les conteneurs ont `restart: unless-stopped` : ils continuent de tourner après la fermeture du terminal SSH, et redémarrent seuls si la VM redémarre.

## Étape 5 : déploiement automatique (GitLab CI/CD)

Le fichier `.gitlab-ci.yml` se connecte à la VM en SSH après chaque merge sur `main`. Il faut lui donner une clé **dédiée**.

Sur la VM :

```bash
ssh-keygen -t ed25519 -f ~/cle_ci -N "" -C "gitlab-ci"
cat ~/cle_ci.pub >> ~/.ssh/authorized_keys
base64 -w0 ~/cle_ci; echo   # clé PRIVÉE encodée sur une ligne : à copier dans Etulab
rm ~/cle_ci ~/cle_ci.pub     # puis à supprimer de la VM
```

Sur Etulab : **Settings → CI/CD → Variables → Add variable**.

| Clé | Valeur | Type | Options |
|---|---|---|---|
| `SSH_PRIVATE_KEY_B64` | la ligne affichée par `base64 -w0` | Variable | **Masked** + Protect variable |
| `VPS_HOST` | l'IP publique de la VM | Variable | Protect variable |
| `VPS_USER` | `azureuser` | Variable | Protect variable |

> Les variables « protégées » ne sont disponibles que sur `main`, qui est protégée par défaut. Aucune clé ni aucun mot de passe n'est écrit dans le dépôt. Tant que `VPS_HOST` n'existe pas, le job `deploy` ne se lance pas.

Test : fusionner une Merge Request sur `main`, puis ouvrir **Build → Pipelines**. Les jobs `lint`, `tests` et `deploy` doivent passer au vert.

## Coûts : surveiller les crédits

Une VM de 8 Go coûte environ **0,08 $ par heure**, soit environ 60 $ par mois si elle tourne en permanence. Les 100 $ de crédits durent donc **environ 7 semaines** en continu.

- **Laisser la VM allumée** pendant la période d'évaluation du projet.
- **Ensuite, l'arrêter** depuis le portail (bouton **Arrêter**, statut « Arrêtée (désallouée) ») : on ne paie alors presque plus rien, seulement le disque.
- Le solde se consulte sur **https://www.microsoftazuresponsorships.com/Balance**.
- Quand les crédits sont épuisés, Azure **arrête** les ressources. Aucun prélèvement n'a lieu, puisqu'aucune carte n'est enregistrée.

## En cas de problème

| Symptôme | Piste |
|---|---|
| La page ne s'ouvre pas depuis le navigateur | règles de port 8501 / 8000 manquantes (étape 1) |
| `/health` renvoie 503 | `docker compose logs db` |
| Le chatbot répond « Le modèle de langage est indisponible » | modèles pas encore téléchargés : `docker compose logs ollama-pull` |
| Réponses très lentes, VM qui sature | vérifier `free -h` : il faut 8 Go de RAM |
| Le job `deploy` échoue sur `error in libcrypto` ou `Permission denied (publickey)` | variable `SSH_PRIVATE_KEY_B64` incomplète, ou clé collée en plusieurs lignes au lieu de la ligne base64 |
| Le job `deploy` échoue sur `git pull` | deploy key manquante sur Etulab (étape 3) |

## Autre fournisseur

Le même guide fonctionne sur n'importe quelle VM Ubuntu accessible en SSH, avec 8 Go de RAM, par exemple Oracle Cloud Free Tier (2 OCPU, 12 Go, carte bancaire demandée). Sur Oracle, il faut en plus ouvrir les ports dans `iptables` :

```bash
sudo iptables -I INPUT 5 -p tcp --dport 8501 -j ACCEPT
sudo iptables -I INPUT 5 -p tcp --dport 8000 -j ACCEPT
sudo apt install -y iptables-persistent && sudo netfilter-persistent save
```
