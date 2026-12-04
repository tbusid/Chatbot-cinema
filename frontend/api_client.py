"""Appels à l'API FastAPI. Le frontend ne parle jamais directement au LLM ni à la base."""

import os

import requests

API_URL = os.getenv("API_URL", "http://localhost:8000")
TIMEOUT = 900  # secondes : sur un serveur sans GPU, une réponse peut prendre plusieurs minutes


class ApiError(Exception):
    """L'API est injoignable ou a renvoyé une erreur."""


def _request(method: str, route: str, **kwargs):
    try:
        response = requests.request(method, f"{API_URL}{route}", timeout=TIMEOUT, **kwargs)
    except requests.RequestException as error:
        raise ApiError("Impossible de joindre l'API. Est-elle démarrée ?") from error
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ApiError(f"Erreur {response.status_code} : {detail}")
    return response.json()


def send_message(user_id: str, message: str, conversation_id: int | None) -> dict:
    """Envoie une question ; crée la conversation si conversation_id est None."""
    return _request("POST", "/chat", json={
        "user_id": user_id, "message": message, "conversation_id": conversation_id})


def get_films() -> list[dict]:
    """Films à l'affiche."""
    return _request("GET", "/films")


def list_conversations(user_id: str) -> list[dict]:
    """Conversations de l'utilisateur, la plus récente en premier."""
    return _request("GET", f"/conversations/{user_id}")


def get_messages(user_id: str, conversation_id: int) -> list[dict]:
    """Messages d'une conversation, dans l'ordre."""
    return _request("GET", f"/conversations/{user_id}/{conversation_id}")


def delete_conversation(user_id: str, conversation_id: int) -> dict:
    """Supprime une conversation de l'utilisateur."""
    return _request("DELETE", f"/conversations/{user_id}/{conversation_id}")


def delete_all_conversations(user_id: str) -> dict:
    """Supprime tout l'historique de l'utilisateur."""
    return _request("DELETE", f"/conversations/{user_id}")
