# Journal des expériences (pour le rapport)

Tests faits le 25/11/2026 avec les vrais modèles Ollama (`qwen2.5:3b` et `nomic-embed-text`).
Les tools tournaient sur des données simulées identiques à `02_donnees.sql`.

## 1. Recherche documentaire (RAG)

15 questions dont la réponse est dans les documents, plus 5 questions hors sujet.
On mesure si le bon passage est retrouvé.

| Configuration | Bon passage en 1re position | Bon passage dans le top 4 |
|---|---|---|
| Embeddings avec préfixes `search_query:` / `search_document:` | 10 / 15 | 12 / 15 |
| Embeddings sans préfixe | 11 / 15 | 13 / 15 |
| **Hybride : embeddings + mots-clés (RRF)** ✅ retenu | 11 / 15 | **14 / 15** |

- Les préfixes recommandés par nomic dégradent les résultats sur nos textes en français.
- Les embeddings seuls ratent des mots précis (« étudiant », « chien »). La recherche par mots-clés les retrouve.
- **Seuil de similarité** : questions du domaine entre 0,19 et 0,37 de distance, questions hors sujet entre 0,33 et 0,39. Les deux zones se chevauchent : un seuil ne peut pas séparer les questions hors sujet. Seuil gardé à 0,6 (il n'écarte que les passages très éloignés). Le refus du hors-sujet est confié au prompt.

## 2. LLM et tools (16 questions)

| Version | Réponses correctes | Problèmes observés |
|---|---|---|
| v1 : prompt long, tools `titre` + `genre` | 8 / 14 | réponse vide, prix du pop-corn inventé, répond « Canberra », titre mis dans `genre`, mauvais tool, résumé ignoré |
| v2 : prompt à règles numérotées, phrases de refus imposées, paramètre `film` unique | 14 / 16 | « demain » converti au mauvais jour, filtre « après 18 h » ajouté sans raison |
| **v3 : v2 + corrections dans le code** ✅ retenu | **16 / 16** (2 passages) | — |

Corrections ajoutées dans le code (v3) :
- **Contexte Ollama** porté à 8 192 tokens : par défaut, 2 048 tokens coupaient le prompt.
- **Dates relatives** (« demain », « samedi », « ce soir ») calculées par le code et ajoutées à la question.
- **Garde-fous sur les paramètres** : le filtre horaire est retiré si la question ne parle pas d'heure, le genre est ajouté s'il est oublié, et un appel à `rechercher_films` avec une date est redirigé vers `trouver_seances`.
- **Réponse vide** : on relance le modèle une fois. Sinon, on répond « Je n'ai pas cette information. »

Temps de réponse moyen sur un Mac M-series : environ 5 à 8 secondes par question.

## 3. Évaluation de bout en bout (vraie base PostgreSQL + API + vrai modèle)

Script : `evaluation/evaluer.py`, avec 26 questions dans `evaluation/questions.json` : 14 « documents », 7 « base de données », 5 « refus ». Résultats détaillés : `evaluation/resultats.csv`.

| Étape | RAG | Tools | Refus | Total | Temps moyen |
|---|---|---|---|---|---|
| Première mesure (top_k = 4) | 12/14 | 6/7 | 5/5 | 23/26 | 11,1 s |
| + synonymes (« coûte » → « tarif »), top_k = 6, mot « place » ignoré, « week-end » converti en dates | 13/14 | 7/7 | 5/5 | **25/26 (96 %)** | 8,9 s |

Recherche documentaire mesurée dans PostgreSQL (15 questions, bon passage dans le top k) :
- top_k = 4 : 13/15
- top_k = 6 : 15/15 ✅ retenu

Sécurité testée : `x' OR 1=1 --` envoyé comme titre de film renvoie « Aucun résultat trouvé ». `'; DROP TABLE chunks; --` comme question est traité comme du texte normal.

## 4. Temps de réponse

Mesure du détail d'une réponse : recherche RAG 0,2 s, appels au LLM 3 à 8 s chacun. **Presque tout le temps est passé dans le LLM**, qui relit environ 2 500 tokens à chaque appel.

| Essai | Qualité | Temps moyen | Décision |
|---|---|---|---|
| Docker limité à 2 Go au lieu de 4 (le Mac de 8 Go utilisait 6 Go de swap) | inchangée | — | ✅ gardé |
| Modèle gardé en mémoire 30 min (`keep_alive`) au lieu de 5 | inchangée | évite un rechargement de plusieurs secondes après une pause | ✅ gardé |
| Extraits déplacés du prompt système vers le message utilisateur, pour mettre en cache consignes et tools | **21-22/26** (le modèle n'appelle plus les tools et écrit même un poème) | 8,0 s au lieu de 8,9 s | ❌ abandonné : le gain d'une seconde ne vaut pas la perte de qualité |

Conclusion : avec un modèle de 3B, la place des consignes compte beaucoup. Les règles doivent rester dans le prompt système, avec les extraits.

## 5. Questions en langage SMS et jargon interne

Bug trouvé en testant l'interface : à « c quoi le tarif », le chatbot répondait « je vais utiliser le tool trouver_seances. Pourriez-vous me donner plus de détails ? ». Il montrait du jargon interne au client et ne donnait pas les tarifs, pourtant présents dans les documents.

Cause : le prompt citait « un prix » comme exemple d'information absente, et rien n'interdisait de parler des tools.

| Essai | Résultat (28 questions, dont 2 en langage SMS) |
|---|---|
| Prompt précédent | 25/28 : les 2 questions SMS échouent |
| + règle « tarif des places en général », « ne parle jamais des tools » | 25/28 : questions SMS OK, mais le pop-corn invente un prix |
| + température 0 au lieu de 0,2 | 25/28 : le modèle devient rigide, il pose des questions au lieu de répondre |
| **+ garde-fou dans le code : si la réponse contient « tool », « outil » ou « extrait », on demande au modèle de la réécrire pour un client** (température 0,2) ✅ | **26/28** |

Conclusion : avec un petit modèle, une règle de plus dans le prompt peut corriger un cas et en casser un autre. Un garde-fou vérifié par le code est plus fiable.

Échecs restants, variables d'un essai à l'autre : « Le Dernier Hiver, il est bien ? » (le modèle dit ne pas savoir, alors que la critique est dans les extraits) et « Quels films sont interdits aux moins de 16 ans ? » (le modèle répond depuis les extraits sans appeler le tool, et la liste est incomplète).

Échec observé plus tôt : « Qui joue dans Les Ombres du Vieux-Port ? ». Le modèle répond « Je n'ai pas cette information. » alors que les acteurs sont dans l'extrait : il est trop prudent.

## Limites restantes

- Le modèle recopie parfois des détails d'un autre film quand plusieurs fiches sont dans le contexte (exemple : les acteurs de *Code Rouge*).
- Le RAG ne regarde que la dernière question : une relance comme « et pour les enfants ? » peut manquer de contexte.
- Le modèle 3B répond parfois « Je n'ai pas cette information » alors que la réponse est dans les extraits. Il est prudent, au risque d'être trop prudent.
