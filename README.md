# 🎬 CinéBot — l'assistant du cinéma Le Lumière

Projet Python — Master 2 Data Science.

CinéBot est un chatbot qui répond aux questions des spectateurs du cinéma **Le Lumière** (Marseille), un cinéma fictif inventé pour le projet.

Il utilise deux sources d'information :

| Source | Contenu | Exemple de question |
|---|---|---|
| **Documents (RAG)** | fiches des films (résumé, critique), règlement, tarifs et réductions, carte fidélité, FAQ | « De quoi parle *Orbite Zéro* ? », « Est-ce que je peux venir avec mon chien ? » |
| **Base PostgreSQL (tools)** | films, salles, séances, places restantes, prix | « Quelles séances ce soir pour une comédie ? », « Reste-t-il des places pour *Vitesse Max* samedi ? » |

> Les films sont **inventés** : le LLM ne peut pas les connaître, donc une bonne réponse prouve qu'il utilise vraiment les documents (RAG) ou la base (tools), et pas ses connaissances générales.

> **Hackathon « LLMs in Data Science » (4 décembre 2026)** : voir [docs/hackathon/README.md](docs/hackathon/README.md) (boucle d'agent, trace, comparaison avec une baseline, slides).

## Structure du dépôt

```
chatbot-cinema/
├── frontend/              # Interface Streamlit
├── backend/
│   ├── data/
│   │   ├── documents/     # Documents du RAG (Markdown)
│   │   └── sql/           # Création des tables + données
│   └── src/
│       ├── api/           # Routes FastAPI
│       ├── rag/           # Découpage, embeddings, recherche
│       ├── tools/         # Fonctions qui interrogent PostgreSQL
│       ├── database/      # Connexion à PostgreSQL
│       └── llm/           # Appels au modèle + prompts
├── docs/                  # Organisation du projet (issues, etc.)
├── docker-compose.yml
├── .gitlab-ci.yml
└── .env.example
```

## Lancer le projet en local

**Prérequis :** Docker Desktop (ou Docker + Docker Compose), environ 8 Go de RAM libres.

```bash
git clone git@etulab.univ-amu.fr:c23028683/chatbot-cinema.git
cd chatbot-cinema
cp .env.example .env        # puis changer POSTGRES_PASSWORD dans .env
docker compose up -d --build
```

Le premier lancement prend plusieurs minutes : il télécharge les modèles `qwen2.5:3b` et `nomic-embed-text`, puis indexe les documents.

| Service | Adresse |
|---|---|
| Interface Streamlit | http://localhost:8501 |
| API FastAPI (documentation) | http://localhost:8000/docs |

**Ordinateur avec peu de RAM (8 Go)** : utiliser l'Ollama installé sur l'ordinateur au lieu du conteneur.

```bash
ollama pull qwen2.5:3b && ollama pull nomic-embed-text
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build db backend frontend
```

Commandes utiles :

```bash
docker compose logs -f backend   # voir les logs de l'API
docker compose down              # tout arrêter
docker compose down -v           # tout arrêter ET effacer la base (séances régénérées au prochain lancement)
```

### Les conteneurs

| Conteneur | Image | Rôle |
|---|---|---|
| `db` | pgvector/pgvector:pg16 | PostgreSQL + pgvector (données, historique, index RAG) |
| `ollama` | ollama/ollama | sert le LLM et le modèle d'embeddings |
| `ollama-pull` | ollama/ollama | télécharge les modèles au premier lancement, puis s'arrête |
| `backend` | `backend/Dockerfile` | API FastAPI |
| `frontend` | `frontend/Dockerfile` | interface Streamlit |

## Base de données

Les scripts dans `backend/data/sql/` sont exécutés automatiquement par PostgreSQL au premier démarrage du conteneur :

- `01_schema.sql` : création des tables `films`, `salles`, `seances`, `conversations`, `messages`, `chunks`.
- `02_donnees.sql` : 12 films, 5 salles et environ 500 séances sur les 30 jours qui suivent la création de la base.

> Les séances sont calculées à partir de la date du jour. Pour les régénérer, supprimer le volume Docker de la base et relancer.

## Backend : comment le chatbot répond

1. **RAG hybride** : on combine deux classements des extraits de documents, la proximité de sens (embeddings `nomic-embed-text` + pgvector, distance cosinus) et les mots-clés (recherche plein texte PostgreSQL en français). Les deux classements sont fusionnés (Reciprocal Rank Fusion) et on garde les 4 meilleurs extraits.
2. **LLM** (`qwen2.5:3b` via Ollama) : il reçoit le prompt système (rôle, règles, date du jour, extraits), l'historique récent et la question.
3. **Tools** : si besoin, le LLM appelle un tool, le backend exécute la requête SQL et renvoie le résultat au LLM, qui rédige la réponse.

| Tool | Rôle |
|---|---|
| `trouver_seances(film, date, apres_heure, langue)` | horaires, salle, prix, places restantes |
| `rechercher_films(film, classification)` | films à l'affiche |
| `infos_salles()` | salles, capacité, accessibilité |

`film` accepte un titre ou un genre. Le code corrige aussi les erreurs fréquentes du modèle : dates relatives (« demain », « samedi ») calculées par le code, filtre horaire retiré s'il n'est pas demandé, genre ajouté s'il est oublié, mauvais tool redirigé.

Les requêtes SQL sont **paramétrées** (`%s`) : ce qu'envoie le LLM n'est jamais collé dans le SQL, donc pas d'injection SQL.

Les paramètres (taille des chunks, top_k, seuil, modèle, température...) sont dans [backend/src/config.py](backend/src/config.py) et les prompts dans [backend/src/llm/prompts.py](backend/src/llm/prompts.py).

### Routes de l'API

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/chat` | envoyer un message (crée la conversation si `conversation_id` est vide) |
| GET | `/conversations/{user_id}` | lister les conversations |
| GET | `/conversations/{user_id}/{conversation_id}` | messages d'une conversation |
| DELETE | `/conversations/{user_id}` | supprimer tout l'historique |
| DELETE | `/conversations/{user_id}/{conversation_id}` | supprimer une conversation |
| GET | `/health` | vérifier que l'API et la base fonctionnent |

Documentation interactive : `http://localhost:8000/docs`.

## Tests et qualité du code

```bash
cd backend && python -m pytest -q     # 22 tests (base de données et LLM simulés)
ruff check .                          # style PEP8 (règles dans ruff.toml)
python evaluation/evaluer.py          # évaluation du chatbot sur 26 questions (API lancée)
```

Les résultats des expériences (RAG, prompts, temps de réponse) sont dans [docs/EXPERIENCES.md](docs/EXPERIENCES.md).

## Déploiement et CI/CD

L'application est déployée sur une VM Azure for Students (Ubuntu 24.04, 2 vCPU, 8 Go de RAM) avec le même `docker-compose.yml`. Le guide complet est dans [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).

Le pipeline [.gitlab-ci.yml](.gitlab-ci.yml) :
1. **lint** et **tests** sur chaque branche et chaque Merge Request ;
2. **deploy** après un merge sur `main` : connexion SSH à la VM, `git pull`, puis `docker compose up -d --build`.

Les secrets (clé SSH, IP) sont dans les variables CI/CD d'Etulab, jamais dans le dépôt.

**Application en ligne :** _URL à ajouter après le déploiement_
