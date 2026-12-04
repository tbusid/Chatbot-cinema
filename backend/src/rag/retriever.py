"""Recherche des chunks les plus utiles pour une question (recherche hybride).

Deux classements sont combinés :
1. Sémantique : distance cosinus entre l'embedding de la question et celui
   des chunks (`<=>` de pgvector). Trouve les reformulations
   (« rembourser mon billet » -> « Remboursement et échange »).
2. Mots-clés : recherche plein texte PostgreSQL en français (racines des
   mots : « chiens » -> « chien »). Trouve les mots précis que les embeddings
   ratent (« étudiant », « chien »).

Les deux classements sont fusionnés avec la Reciprocal Rank Fusion :
score = 1 / (RRF_K + rang_sémantique) + 1 / (RRF_K + rang_mots_clés).
Mesuré sur 15 questions : bon passage dans le top 4 pour 14/15 en hybride,
contre 12/15 avec les embeddings seuls.
"""

import re
import unicodedata

from src import config
from src.database.connection import get_connection
from src.llm.ollama_client import embed
from src.rag.ingest import to_pgvector

# Le préfixe recommandé par nomic ("search_query: ") donne de moins bons
# résultats sur nos documents en français : on ne l'utilise pas.
QUERY_PREFIX = ""

# Mots trop fréquents dans notre domaine pour aider la recherche par mots-clés
# (« place » apparaît partout : il noyait « étudiant » dans « prix d'une place étudiant »)
MOTS_IGNORES = {"film", "films", "cinema", "combien", "quel", "quelle", "quels", "quelles",
                "faire", "peut", "peux", "est", "sont", "pour", "dans", "avec", "comment",
                "place", "places", "une", "des", "les"}

# Enrichissement de la requête : les questions disent « combien ça coûte »,
# les documents disent « tarif ». On ajoute les mots du vocabulaire des documents.
SYNONYMES = {
    "coute": ["tarif", "prix"], "coutent": ["tarif", "prix"], "prix": ["tarif"],
    "payer": ["tarif", "prix"], "cher": ["tarif", "prix"], "combien": ["tarif"],
    "enfant": ["enfants"], "gamin": ["enfants"], "rembourser": ["remboursement"],
    "handicape": ["mobilite", "fauteuil"], "garer": ["parking"], "voiture": ["parking"],
}

SEARCH_QUERY = """
    WITH semantique AS (
        SELECT id,
               embedding <=> %(vecteur)s::vector AS distance,
               ROW_NUMBER() OVER (ORDER BY embedding <=> %(vecteur)s::vector) AS rang
        FROM chunks
    ),
    mots_cles AS (
        SELECT id,
               ROW_NUMBER() OVER (ORDER BY ts_rank(
                   to_tsvector('french', unaccent(contenu)),
                   to_tsquery('french', %(mots)s)) DESC) AS rang
        FROM chunks
        WHERE to_tsvector('french', unaccent(contenu)) @@ to_tsquery('french', %(mots)s)
    )
    SELECT c.source, c.titre, c.contenu, s.distance,
           1.0 / (%(rrf_k)s + s.rang) + COALESCE(1.0 / (%(rrf_k)s + m.rang), 0) AS score
    FROM chunks c
    JOIN semantique s ON s.id = c.id
    LEFT JOIN mots_cles m ON m.id = c.id
    ORDER BY score DESC
    LIMIT %(top_k)s
"""


def build_keyword_query(question: str) -> str | None:
    """Transforme la question en requête plein texte : 'mot1 | mot2 | ...'.

    On enlève accents et ponctuation et on ne garde que des lettres/chiffres :
    la requête ne peut donc contenir aucun opérateur spécial.
    Renvoie None s'il ne reste aucun mot utile.
    """
    texte = unicodedata.normalize("NFD", question.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    mots = re.findall(r"[a-z0-9]+", texte)
    mots += [synonyme for mot in mots for synonyme in SYNONYMES.get(mot, [])]
    mots = [m for m in mots if len(m) > 2 and m not in MOTS_IGNORES]
    return " | ".join(dict.fromkeys(mots)) or None


def search(question: str, top_k: int = config.TOP_K,
           max_distance: float = config.MAX_DISTANCE) -> list[dict]:
    """Renvoie les `top_k` chunks les plus utiles pour la question.

    Les chunks sémantiquement trop éloignés (distance > max_distance) sont écartés.
    """
    vecteur = to_pgvector(embed([QUERY_PREFIX + question])[0])
    params = {"vecteur": vecteur, "mots": build_keyword_query(question),
              "rrf_k": config.RRF_K, "top_k": top_k}
    with get_connection() as conn:
        rows = conn.execute(SEARCH_QUERY, params).fetchall()
    return [row for row in rows if row["distance"] <= max_distance]


def format_context(chunks: list[dict]) -> str:
    """Met les chunks en forme pour le prompt, avec leur source."""
    if not chunks:
        return "Aucun extrait pertinent n'a été trouvé dans les documents."
    return "\n\n---\n\n".join(
        f"[Source : {chunk['source']}]\n{chunk['contenu']}" for chunk in chunks
    )
