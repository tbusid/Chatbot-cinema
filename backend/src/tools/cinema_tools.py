"""Tools mis à disposition du LLM pour interroger PostgreSQL.

Chaque tool :
- correspond à une action précise ;
- vérifie ses paramètres (format de date, d'heure...) ;
- utilise uniquement des requêtes paramétrées (%s) : le texte envoyé par
  le LLM n'est jamais inséré dans le SQL, donc pas d'injection SQL possible.

Choix de conception : un seul paramètre `film` accepte un titre OU un genre.
Avec deux paramètres séparés, le petit modèle (3B) mettait parfois le titre
dans `genre` (« Vitesse Max » cherché comme genre -> aucun résultat).
"""

import inspect
import json
import logging
from datetime import datetime

import psycopg

from src.database.connection import get_connection

logger = logging.getLogger(__name__)

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MAX_RESULTATS = 20

# Condition SQL commune : le texte cherché correspond au titre OU au genre (sans accents)
CONDITION_FILM = ("(unaccent(f.titre) ILIKE unaccent(%s) "
                  "OR unaccent(f.genre) ILIKE unaccent(%s))")


class ToolInputError(ValueError):
    """Paramètre invalide envoyé par le LLM."""


# ---------------------------------------------------------------------
# Petites fonctions utilitaires
# ---------------------------------------------------------------------

def _clean(value) -> str | None:
    """Le LLM envoie parfois "", "null" ou "None" au lieu de rien : on normalise."""
    if value is None:
        return None
    value = str(value).strip()
    return None if value.lower() in ("", "null", "none") else value


def _parse_date(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError as error:
        raise ToolInputError(f"Date invalide '{value}' : format attendu AAAA-MM-JJ.") from error


def _parse_heure(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%H:%M")
    except ValueError as error:
        raise ToolInputError(f"Heure invalide '{value}' : format attendu HH:MM.") from error


def _format_date(moment: datetime) -> str:
    """Ex. : 'samedi 28/11/2026 à 20h45'."""
    return f"{JOURS[moment.weekday()]} {moment:%d/%m/%Y} à {moment:%Hh%M}"


# ---------------------------------------------------------------------
# Les tools
# ---------------------------------------------------------------------

def rechercher_films(film=None, classification=None) -> list[dict]:
    """Liste les films à l'affiche (filtre optionnel : titre/genre, âge)."""
    film, classification = _clean(film), _clean(classification)
    conditions, params = [], []
    if film:
        conditions.append(CONDITION_FILM)
        params += [f"%{film}%", f"%{film}%"]
    if classification:
        conditions.append("f.classification = %s")
        params.append(classification)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    query = f"""
        SELECT f.titre, f.genre, f.realisateur, f.duree_min, f.classification,
               f.note_presse,
               COUNT(s.id) FILTER (WHERE s.date_heure >= NOW()) AS seances_a_venir
        FROM films f
        LEFT JOIN seances s ON s.film_id = f.id
        {where}
        GROUP BY f.id
        ORDER BY f.titre
    """
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [{**row, "note_presse": float(row["note_presse"])} for row in rows]


def trouver_seances(film=None, date=None, apres_heure=None, langue=None) -> list[dict]:
    """Cherche les prochaines séances (horaire, salle, prix, places restantes)."""
    film, langue = _clean(film), _clean(langue)
    date, apres_heure = _clean(date), _clean(apres_heure)

    conditions, params = ["s.date_heure >= NOW()"], []
    if film:
        conditions.append(CONDITION_FILM)
        params += [f"%{film}%", f"%{film}%"]
    if date:
        conditions.append("s.date_heure::date = %s")
        params.append(_parse_date(date).date())
    if apres_heure:
        conditions.append("s.date_heure::time >= %s")
        params.append(_parse_heure(apres_heure).time())
    if langue:
        conditions.append("s.langue = %s")
        params.append(langue.upper())

    query = f"""
        SELECT f.titre, f.genre, sa.nom AS salle, sa.type_salle, s.date_heure,
               s.langue, s.prix, s.places_restantes
        FROM seances s
        JOIN films f ON f.id = s.film_id
        JOIN salles sa ON sa.id = s.salle_id
        WHERE {" AND ".join(conditions)}
        ORDER BY s.date_heure
        LIMIT {MAX_RESULTATS}
    """
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    return [
        {
            "film": row["titre"],
            "genre": row["genre"],
            "salle": f"{row['salle']} ({row['type_salle']})",
            "quand": _format_date(row["date_heure"]),
            "langue": row["langue"],
            "prix_tarif_plein": f"{row['prix']:.2f} €",
            "places_restantes": row["places_restantes"],
            "complet": row["places_restantes"] == 0,
        }
        for row in rows
    ]


def infos_salles() -> list[dict]:
    """Liste les salles : type, capacité et accessibilité fauteuil roulant."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT nom, type_salle, capacite, accessible_pmr FROM salles ORDER BY id"
        ).fetchall()


# ---------------------------------------------------------------------
# Description des tools pour le LLM (format attendu par Ollama)
# ---------------------------------------------------------------------

DESCRIPTION_FILM = ("Titre du film OU genre (Action, Animation, Comédie, Documentaire, "
                    "Drame, Horreur, Romance, Science-fiction, Thriller). Vide = tous.")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "trouver_seances",
            "description": (
                "Programme des séances : jour, heure, salle, langue, prix et places "
                "restantes. À utiliser dès que la question parle d'un moment (ce soir, "
                "demain, samedi...), d'un horaire, de places disponibles ou du prix "
                "d'une séance."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "film": {"type": "string", "description": DESCRIPTION_FILM},
                    "date": {"type": "string", "description": "Jour au format AAAA-MM-JJ"},
                    "apres_heure": {
                        "type": "string",
                        "description": "Heure minimale HH:MM (18:00 pour « ce soir »)",
                    },
                    "langue": {"type": "string", "enum": ["VF", "VOST", "VFST"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rechercher_films",
            "description": (
                "Liste des films à l'affiche : genre, réalisateur, durée, âge minimum "
                "et note de la presse. Ne donne PAS les horaires ni le résumé."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "film": {"type": "string", "description": DESCRIPTION_FILM},
                    "classification": {
                        "type": "string",
                        "enum": ["Tous publics", "-12", "-16"],
                        "description": "Restriction d'âge",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "infos_salles",
            "description": "Liste des salles du cinéma : type (Standard, IMAX, 4DX), "
                           "capacité et accessibilité en fauteuil roulant.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

_FONCTIONS = {
    "rechercher_films": rechercher_films,
    "trouver_seances": trouver_seances,
    "infos_salles": infos_salles,
}


def execute_tool(name: str, arguments: dict) -> str:
    """Exécute un tool demandé par le LLM et renvoie le résultat en JSON.

    Les erreurs sont renvoyées au LLM sous forme de message, pour qu'il
    puisse corriger sa demande ou expliquer le problème à l'utilisateur.
    """
    arguments = dict(arguments or {})
    # Correction d'une erreur fréquente du petit modèle : il demande des horaires
    # (date, heure) à rechercher_films, qui ne les connaît pas -> trouver_seances.
    if name == "rechercher_films" and ({"date", "apres_heure"} & arguments.keys()):
        name = "trouver_seances"

    fonction = _FONCTIONS.get(name)
    if fonction is None:
        return json.dumps({"erreur": f"Tool inconnu : {name}"}, ensure_ascii=False)

    # On ignore les paramètres que le tool n'accepte pas, au lieu de planter
    acceptes = inspect.signature(fonction).parameters
    arguments = {cle: valeur for cle, valeur in arguments.items() if cle in acceptes}
    try:
        resultat = fonction(**arguments)
    except (ToolInputError, TypeError) as error:
        return json.dumps({"erreur": str(error)}, ensure_ascii=False)
    except psycopg.Error:
        logger.exception("Erreur SQL dans le tool %s", name)
        return json.dumps({"erreur": "Base de données indisponible."}, ensure_ascii=False)
    if not resultat:
        return json.dumps({"resultat": "Aucun résultat trouvé."}, ensure_ascii=False)
    return json.dumps(resultat, ensure_ascii=False, default=str)
