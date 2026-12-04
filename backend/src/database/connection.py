"""Connexion à PostgreSQL."""

import psycopg
from psycopg.rows import dict_row

from src import config


def get_connection() -> psycopg.Connection:
    """Ouvre une connexion à la base.

    À utiliser avec `with` : la transaction est validée (commit) à la sortie
    du bloc, annulée en cas d'erreur, et la connexion est fermée.
    Les lignes sont renvoyées sous forme de dictionnaires.
    """
    return psycopg.connect(
        host=config.POSTGRES_HOST,
        port=config.POSTGRES_PORT,
        dbname=config.POSTGRES_DB,
        user=config.POSTGRES_USER,
        password=config.POSTGRES_PASSWORD,
        row_factory=dict_row,
    )
