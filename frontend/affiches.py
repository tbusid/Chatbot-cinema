"""Illustrations originales des affiches de films.

Les films du cinéma Le Lumière sont fictifs : il n'existe pas de vraies affiches.
Chaque film a donc une illustration vectorielle dessinée pour le projet, dans
frontend/affiches/<titre-sans-accents>.svg (160 x 240). Elle sert de fond à la
carte, et le titre est ajouté par-dessus en HTML (voir interface.py).
"""

import re
import unicodedata
from base64 import b64encode
from pathlib import Path

DOSSIER = Path(__file__).parent / "affiches"


def nom_fichier(titre: str) -> str:
    """« Orbite Zéro » -> « orbite-zero.svg »."""
    texte = unicodedata.normalize("NFD", titre.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", texte).strip("-") + ".svg"


def image_affiche(titre: str) -> str | None:
    """Illustration du film en « data URI » (pour <img src=...>), ou None si absente."""
    chemin = DOSSIER / nom_fichier(titre)
    if not chemin.exists():
        return None
    return "data:image/svg+xml;base64," + b64encode(chemin.read_bytes()).decode("ascii")
