# Organisation GitLab : issues et répartition

Ce fichier sert de guide pour créer les issues sur GitLab (**Plan → Issues → New issue**).
Chaque issue est traitée sur sa propre branche, puis intégrée avec une Merge Request relue par un autre membre.

## Répartition (binôme : Amine et Anis)

| # | Issue | Responsable | Relecteur | Échéance |
|---|---|---|---|---|
| 1 | Définir le cas d'usage et la structure du dépôt | Amine | Anis | 25 nov |
| 2 | Écrire les documents du RAG | Amine | Anis | 25 nov |
| 3 | Créer le schéma PostgreSQL et les données simulées | Amine | Anis | 25 nov |
| 4 | Pipeline RAG : découpage, embeddings, indexation, recherche | Amine | Anis | 27 nov |
| 5 | Tools SQL (séances, films, salles) | Amine | Anis | 27 nov |
| 6 | Module LLM : prompts et choix RAG / tool | Amine | Anis | 27 nov |
| 7 | API FastAPI + gestion de l'historique | Amine | Anis | 28 nov |
| 8 | Interface Streamlit | Amine | Anis | 29 nov |
| 9 | Dockerfiles et docker-compose | Amine | Anis | 29 nov |
| 10 | Déploiement sur la VM Oracle | Anis | Amine | 1 déc |
| 11 | Pipeline GitLab CI/CD (déploiement en SSH) | Anis | Amine | 1 déc |
| 12 | README, évaluation et rapport PDF | Anis + Amine | Amine + Anis | 2 déc |

## Commandes pour chaque issue

Exemple avec l'issue 3 :

```bash
git checkout main
git pull
git checkout -b 3-schema-postgresql
# ... travail ...
git add backend/data/sql
git commit -m "Ajout du schéma PostgreSQL et des données simulées (#3)"
git push -u origin 3-schema-postgresql
```

Ensuite, sur GitLab : **Create merge request**, ajouter `Closes #3` dans la description, choisir le relecteur, puis fusionner après sa relecture.

## Règles

- Ne jamais travailler directement sur `main`.
- Des commits petits et fréquents, avec des messages clairs en français.
- Jamais de mot de passe, de clé SSH ou de fichier `.env` dans Git.
