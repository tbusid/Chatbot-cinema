"""Ingestion des documents : lecture, découpage, embeddings, indexation.

Lancement manuel (réindexe tout) :
    python -m src.rag.ingest
"""

import logging

from src import config
from src.database.connection import get_connection
from src.llm.ollama_client import embed
from src.rag.chunking import chunk_document

logger = logging.getLogger(__name__)

BATCH_SIZE = 16  # nombre de chunks envoyés en une fois à Ollama
# nomic-embed-text recommande le préfixe "search_document: ". Testé sur nos
# documents en français : les résultats sont meilleurs SANS préfixe, donc vide.
DOCUMENT_PREFIX = ""


def to_pgvector(vector: list[float]) -> str:
    """Convertit une liste Python au format texte de pgvector : '[0.1,0.2,...]'."""
    return "[" + ",".join(str(value) for value in vector) + "]"


def load_chunks() -> list[dict]:
    """Lit tous les documents .md et .txt et renvoie leurs chunks."""
    chunks = []
    for path in sorted(config.DOCUMENTS_DIR.glob("*")):
        if path.suffix in (".md", ".txt"):
            chunks += chunk_document(path.read_text(encoding="utf-8"), path.name)
    return chunks


def count_chunks() -> int:
    """Nombre de chunks déjà présents dans la base."""
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"]


def ingest(force: bool = False) -> int:
    """Indexe les documents. Sans `force`, ne fait rien si l'index existe déjà."""
    if not force and count_chunks() > 0:
        logger.info("Index RAG déjà présent, ingestion ignorée.")
        return count_chunks()

    chunks = load_chunks()
    logger.info("Ingestion de %d chunks...", len(chunks))

    with get_connection() as conn:
        conn.execute("DELETE FROM chunks")
        for start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[start:start + BATCH_SIZE]
            vectors = embed([DOCUMENT_PREFIX + chunk["contenu"] for chunk in batch])
            for chunk, vector in zip(batch, vectors, strict=True):
                conn.execute(
                    "INSERT INTO chunks (source, titre, contenu, embedding) "
                    "VALUES (%s, %s, %s, %s::vector)",
                    (chunk["source"], chunk["titre"], chunk["contenu"], to_pgvector(vector)),
                )

    logger.info("Ingestion terminée : %d chunks indexés.", len(chunks))
    return len(chunks)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest(force=True)
