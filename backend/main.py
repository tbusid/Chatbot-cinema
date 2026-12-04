"""Point d'entrée de l'API.

Lancement : uvicorn main:app --host 0.0.0.0 --port 8000
Documentation interactive : http://localhost:8000/docs
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.routes import router
from src.rag.ingest import ingest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Au démarrage : indexe les documents si ce n'est pas déjà fait."""
    try:
        ingest()
    except Exception as error:  # l'API démarre quand même, /health signalera le problème
        logger.warning("Ingestion RAG impossible au démarrage : %s", error)
    yield


app = FastAPI(
    title="CinéBot API",
    description="Chatbot du cinéma Le Lumière : RAG + tools PostgreSQL + LLM Ollama",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)
