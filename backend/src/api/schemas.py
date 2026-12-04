"""Modèles Pydantic : format des requêtes et des réponses de l'API.

FastAPI vérifie automatiquement les données reçues et renvoie une erreur
422 si elles ne respectent pas ces modèles.
"""

from datetime import datetime

from pydantic import BaseModel, Field

# user_id : lettres, chiffres, point, tiret et underscore uniquement
USER_ID_PATTERN = r"^[A-Za-z0-9_.-]{1,50}$"


class ChatRequest(BaseModel):
    """Message envoyé au chatbot par un utilisateur."""
    user_id: str = Field(pattern=USER_ID_PATTERN, examples=["amine"])
    message: str = Field(min_length=1, max_length=2000,
                         examples=["Quelles séances ce soir ?"])
    conversation_id: int | None = Field(
        default=None, description="Vide pour démarrer une nouvelle conversation")


class Source(BaseModel):
    """Passage de document utilisé pour répondre (fichier et section)."""
    source: str
    titre: str | None


class ChatResponse(BaseModel):
    """Réponse du chatbot, avec ses sources, sa trace et sa consommation."""
    conversation_id: int
    reponse: str
    sources: list[Source]
    tools_utilises: list[str]
    # Trace de la boucle d'agent (étapes, observations, contrôles) et consommation
    trace: list[dict] = []
    usage: dict = {}


class Conversation(BaseModel):
    """Conversation d'un utilisateur (pour la liste de gauche)."""
    id: int
    titre: str
    created_at: datetime
    updated_at: datetime


class Message(BaseModel):
    """Un message d'une conversation (utilisateur ou assistant)."""
    role: str
    content: str
    created_at: datetime


class Film(BaseModel):
    """Film à l'affiche (pour la rangée d'affiches de l'interface)."""
    titre: str
    genre: str
    realisateur: str
    duree_min: int
    classification: str
    note_presse: float
    seances_a_venir: int


class SuppressionResponse(BaseModel):
    """Nombre de conversations supprimées."""
    supprimees: int
