"""Appels HTTP à Ollama : génération de texte (chat) et embeddings."""

import requests

from src import config


class OllamaError(Exception):
    """Ollama est injoignable ou a renvoyé une erreur."""


def _post(route: str, payload: dict) -> dict:
    """Envoie une requête POST à Ollama et renvoie la réponse JSON."""
    try:
        response = requests.post(
            f"{config.OLLAMA_URL}{route}", json=payload, timeout=config.OLLAMA_TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        raise OllamaError(f"Erreur lors de l'appel à Ollama ({route}) : {error}") from error


def chat(messages: list[dict], tools: list[dict] | None = None,
         usage: dict | None = None) -> dict:
    """Envoie la conversation au LLM et renvoie son message de réponse.

    Si `tools` est fourni, le modèle peut répondre par des `tool_calls`
    au lieu d'un texte. Si `usage` est fourni, on y ajoute le nombre d'appels
    et de tokens consommés (pour mesurer le coût d'une réponse).
    """
    payload = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": config.OLLAMA_KEEP_ALIVE,
        "options": {"temperature": config.LLM_TEMPERATURE, "num_ctx": config.LLM_NUM_CTX},
    }
    if tools:
        payload["tools"] = tools
    data = _post("/api/chat", payload)
    if usage is not None:
        usage["appels_llm"] = usage.get("appels_llm", 0) + 1
        usage["tokens_prompt"] = usage.get("tokens_prompt", 0) + data.get("prompt_eval_count", 0)
        usage["tokens_reponse"] = usage.get("tokens_reponse", 0) + data.get("eval_count", 0)
    return data["message"]


def embed(texts: list[str]) -> list[list[float]]:
    """Transforme une liste de textes en vecteurs (embeddings)."""
    data = _post("/api/embed", {"model": config.EMBEDDING_MODEL, "input": texts,
                                "keep_alive": config.OLLAMA_KEEP_ALIVE})
    return data["embeddings"]
