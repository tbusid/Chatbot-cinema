"""Historique des conversations : lecture, écriture et suppression.

Toutes les requêtes utilisent des paramètres (%s) : les valeurs ne sont
jamais collées dans le texte SQL, ce qui empêche les injections SQL.
"""

from src.database.connection import get_connection


def create_conversation(user_id: str, titre: str) -> int:
    """Crée une conversation et renvoie son identifiant."""
    with get_connection() as conn:
        row = conn.execute(
            "INSERT INTO conversations (user_id, titre) VALUES (%s, %s) RETURNING id",
            (user_id, titre),
        ).fetchone()
    return row["id"]


def get_conversation(user_id: str, conversation_id: int) -> dict | None:
    """Renvoie la conversation si elle appartient bien à cet utilisateur."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT id, titre, created_at, updated_at FROM conversations "
            "WHERE id = %s AND user_id = %s",
            (conversation_id, user_id),
        ).fetchone()


def list_conversations(user_id: str) -> list[dict]:
    """Liste les conversations d'un utilisateur, la plus récente en premier."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT id, titre, created_at, updated_at FROM conversations "
            "WHERE user_id = %s ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()


def get_messages(conversation_id: int, limit: int | None = None) -> list[dict]:
    """Renvoie les messages dans l'ordre chronologique.

    Avec `limit`, seuls les `limit` derniers messages sont renvoyés.
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT role, content, created_at FROM messages "
            "WHERE conversation_id = %s ORDER BY created_at DESC, id DESC LIMIT %s",
            (conversation_id, limit),  # LIMIT NULL = pas de limite
        ).fetchall()
    return list(reversed(rows))


def add_message(conversation_id: int, role: str, content: str) -> None:
    """Enregistre un message et met à jour la date de la conversation."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (%s, %s, %s)",
            (conversation_id, role, content),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = NOW() WHERE id = %s",
            (conversation_id,),
        )


def delete_conversation(user_id: str, conversation_id: int) -> bool:
    """Supprime une conversation (et ses messages). Renvoie False si introuvable."""
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = %s AND user_id = %s",
            (conversation_id, user_id),
        )
        return cursor.rowcount > 0


def delete_all_conversations(user_id: str) -> int:
    """Supprime tout l'historique d'un utilisateur. Renvoie le nombre supprimé."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM conversations WHERE user_id = %s", (user_id,))
        return cursor.rowcount
