"""Routes de l'API FastAPI."""

import logging

import psycopg
from fastapi import APIRouter, HTTPException, Path

from src import config
from src.api.schemas import (
    USER_ID_PATTERN,
    ChatRequest,
    ChatResponse,
    Conversation,
    Film,
    Message,
    SuppressionResponse,
)
from src.database import history
from src.database.connection import get_connection
from src.llm.chatbot import repondre
from src.llm.ollama_client import OllamaError
from src.tools.cinema_tools import rechercher_films

logger = logging.getLogger(__name__)
router = APIRouter()

UserId = Path(pattern=USER_ID_PATTERN)


@router.get("/health", tags=["Santé"])
def health() -> dict:
    """Vérifie que l'API tourne et que la base de données répond."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Base de données injoignable") from error
    return {"status": "ok"}


@router.get("/films", response_model=list[Film], tags=["Films"])
def films() -> list[dict]:
    """Films à l'affiche (pour la rangée d'affiches de l'interface)."""
    try:
        return rechercher_films()
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Base de données injoignable") from error


@router.post("/chat", response_model=ChatResponse, tags=["Chat"])
def chat(request: ChatRequest) -> dict:
    """Envoie un message au chatbot et enregistre l'échange dans l'historique."""
    # Conversation existante ou nouvelle conversation
    if request.conversation_id is not None:
        if history.get_conversation(request.user_id, request.conversation_id) is None:
            raise HTTPException(status_code=404, detail="Conversation introuvable")
        conversation_id = request.conversation_id
        historique = history.get_messages(conversation_id, limit=config.HISTORY_MAX_MESSAGES)
    else:
        conversation_id = None
        historique = []

    try:
        resultat = repondre(request.message, historique)
    except OllamaError as error:
        logger.error("Erreur Ollama : %s", error)
        raise HTTPException(status_code=503,
                            detail="Le modèle de langage est indisponible") from error

    # On ne crée la conversation qu'une fois la réponse obtenue (pas de conversation vide)
    if conversation_id is None:
        conversation_id = history.create_conversation(request.user_id, request.message[:60])
    history.add_message(conversation_id, "user", request.message)
    history.add_message(conversation_id, "assistant", resultat["reponse"])

    return {"conversation_id": conversation_id, **resultat}


@router.get("/conversations/{user_id}", response_model=list[Conversation],
            tags=["Historique"])
def list_conversations(user_id: str = UserId) -> list[dict]:
    """Liste les conversations d'un utilisateur."""
    return history.list_conversations(user_id)


@router.get("/conversations/{user_id}/{conversation_id}", response_model=list[Message],
            tags=["Historique"])
def get_conversation(conversation_id: int, user_id: str = UserId) -> list[dict]:
    """Renvoie les messages d'une conversation de l'utilisateur."""
    if history.get_conversation(user_id, conversation_id) is None:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return history.get_messages(conversation_id)


@router.delete("/conversations/{user_id}", response_model=SuppressionResponse,
               tags=["Historique"])
def delete_all_conversations(user_id: str = UserId) -> dict:
    """Supprime tout l'historique d'un utilisateur."""
    return {"supprimees": history.delete_all_conversations(user_id)}


@router.delete("/conversations/{user_id}/{conversation_id}",
               response_model=SuppressionResponse, tags=["Historique"])
def delete_conversation(conversation_id: int, user_id: str = UserId) -> dict:
    """Supprime une conversation de l'utilisateur."""
    if not history.delete_conversation(user_id, conversation_id):
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return {"supprimees": 1}
