"""Tests de l'API et de l'orchestration, avec base de données et LLM simulés.

Lancement : cd backend && python -m pytest
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

import main
from src.api import routes
from src.llm import chatbot
from src.llm.prompts import INCONNU

client = TestClient(main.app)


@pytest.fixture
def fausse_base(monkeypatch):
    """Remplace l'historique PostgreSQL par un dictionnaire en mémoire."""
    conversations, messages = {}, []

    def create_conversation(user_id, titre):
        conversations[len(conversations) + 1] = user_id
        return len(conversations)

    monkeypatch.setattr(routes.history, "create_conversation", create_conversation)
    monkeypatch.setattr(routes.history, "add_message",
                        lambda cid, role, content: messages.append((cid, role, content)))
    monkeypatch.setattr(routes.history, "get_conversation",
                        lambda uid, cid: {"id": cid} if conversations.get(cid) == uid else None)
    monkeypatch.setattr(routes.history, "get_messages", lambda cid, limit=None: [])
    monkeypatch.setattr(routes, "repondre", lambda question, historique: {
        "reponse": "Réponse test", "sources": [], "tools_utilises": []})
    return messages


# --- Validation des données ------------------------------------------------------

@pytest.mark.parametrize("corps", [
    {"user_id": "a b'; DROP", "message": "Bonjour"},   # identifiant invalide
    {"user_id": "amine", "message": ""},                # message vide
    {"message": "Bonjour"},                             # identifiant manquant
])
def test_requete_invalide_refusee(corps):
    assert client.post("/chat", json=corps).status_code == 422


# --- Chat et historique -------------------------------------------------------------

def test_chat_enregistre_question_et_reponse(fausse_base):
    reponse = client.post("/chat", json={"user_id": "amine", "message": "Bonjour"})
    assert reponse.status_code == 200
    assert reponse.json()["reponse"] == "Réponse test"
    assert [role for _, role, _ in fausse_base] == ["user", "assistant"]


def test_conversation_d_un_autre_utilisateur_introuvable(fausse_base):
    cid = client.post("/chat", json={"user_id": "amine", "message": "Bonjour"}).json()[
        "conversation_id"]
    reponse = client.post("/chat", json={"user_id": "anis", "message": "Salut",
                                         "conversation_id": cid})
    assert reponse.status_code == 404


def test_health_base_indisponible(monkeypatch):
    def connexion_impossible():
        raise psycopg.OperationalError("pas de base")

    monkeypatch.setattr(routes, "get_connection", connexion_impossible)
    assert client.get("/health").status_code == 503


# --- Orchestration LLM + tools ------------------------------------------------------

def test_boucle_tool_puis_reponse(monkeypatch):
    reponses_llm = iter([
        {"role": "assistant", "content": "",
         "tool_calls": [{"function": {"name": "trouver_seances",
                                      "arguments": {"film": "Orbite"}}}]},
        {"role": "assistant", "content": "Orbite Zéro passe à 20h45."},
    ])
    appels_tools = []
    monkeypatch.setattr(chatbot, "search", lambda question: [])
    monkeypatch.setattr(chatbot, "chat",
                        lambda messages, tools=None, usage=None: next(reponses_llm))
    monkeypatch.setattr(chatbot, "execute_tool",
                        lambda nom, args: appels_tools.append((nom, args)) or "[]")

    resultat = chatbot.repondre("Quand passe Orbite Zéro ?", [])
    assert resultat["reponse"] == "Orbite Zéro passe à 20h45."
    assert resultat["tools_utilises"] == ["trouver_seances"]
    assert appels_tools == [("trouver_seances", {"film": "Orbite"})]


def test_reponse_vide_remplacee(monkeypatch):
    monkeypatch.setattr(chatbot, "search", lambda question: [])
    monkeypatch.setattr(chatbot, "chat", lambda messages, tools=None, usage=None: {"content": ""})
    assert chatbot.repondre("Question", [])["reponse"] == INCONNU


# --- Films à l'affiche ----------------------------------------------------------

def test_films(monkeypatch):
    film = {"titre": "Orbite Zéro", "genre": "Science-fiction", "realisateur": "Hugo Lenoir",
            "duree_min": 142, "classification": "Tous publics", "note_presse": 4.5,
            "seances_a_venir": 41}
    monkeypatch.setattr(routes, "rechercher_films", lambda: [film])
    reponse = client.get("/films")
    assert reponse.status_code == 200
    assert reponse.json()[0]["titre"] == "Orbite Zéro"


def test_trace_echec_puis_correction(monkeypatch):
    """La trace montre l'échec du contrôle « jargon », la réécriture, puis le succès."""
    reponses_llm = iter([
        {"content": "Je vais utiliser le tool trouver_seances."},
        {"content": "Une place coûte 11,50 €."},
    ])
    monkeypatch.setattr(chatbot, "search", lambda question: [])
    monkeypatch.setattr(chatbot, "chat",
                        lambda messages, tools=None, usage=None: next(reponses_llm))
    resultat = chatbot.repondre("c quoi le tarif", [])
    controles = [e["resultat"] for e in resultat["trace"] if e["etape"] == "controle"]
    assert resultat["reponse"] == "Une place coûte 11,50 €."
    assert "échec -> le LLM réécrit sa réponse" in controles
    assert controles[-1] == "ok après correction"
    assert resultat["trace"][-1]["etape"] == "controle"
