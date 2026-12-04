"""Configuration centrale du backend.

Tous les paramètres sont ici : les secrets viennent des variables
d'environnement (fichier .env), les réglages du RAG et du LLM ont une
valeur par défaut modifiable sans toucher au code.
"""

import os
from pathlib import Path

# --- PostgreSQL ---
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
POSTGRES_DB = os.getenv("POSTGRES_DB", "cinema")
POSTGRES_USER = os.getenv("POSTGRES_USER", "cinema")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")

# --- Ollama ---
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
# Testé : 0 rend le modèle plus rigide (il refuse plus souvent de répondre), 0,2 est retenu
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.2"))
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "600"))  # secondes (serveur sans GPU : lent)
# Taille du contexte du LLM (en tokens). Par défaut Ollama coupe à 2048 :
# prompt + extraits + tools + historique dépassent, d'où 8192.
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "8192"))
# Durée pendant laquelle Ollama garde le modèle en mémoire après une question
# (5 min par défaut : le rechargement ajoutait plusieurs secondes).
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")

# --- RAG ---
DOCUMENTS_DIR = Path(__file__).resolve().parent.parent / "data" / "documents"
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))  # taille max d'un chunk (caractères)
CHUNK_OVERLAP_PARAGRAPHS = int(os.getenv("CHUNK_OVERLAP_PARAGRAPHS", "1"))
# Nombre de chunks récupérés. Mesuré : 4 -> 13/15 bons passages, 6 -> 15/15.
TOP_K = int(os.getenv("TOP_K", "6"))
# Distance cosinus maximale (0 = identique, 2 = opposé) : au-delà, le chunk est ignoré.
# Mesuré : questions du domaine 0,19-0,37 ; hors sujet 0,33-0,39. Les deux se
# chevauchent, donc le seuil n'écarte que les chunks très éloignés ; le refus des
# questions hors sujet est géré par le prompt système.
MAX_DISTANCE = float(os.getenv("MAX_DISTANCE", "0.6"))
# Recherche hybride : poids des rangs (Reciprocal Rank Fusion), valeur classique 60
RRF_K = int(os.getenv("RRF_K", "60"))

# --- Conversation ---
TIMEZONE = os.getenv("TIMEZONE", "Europe/Paris")  # pour « aujourd'hui », « ce soir »...
HISTORY_MAX_MESSAGES = int(os.getenv("HISTORY_MAX_MESSAGES", "10"))
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "3"))
