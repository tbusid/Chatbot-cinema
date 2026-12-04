"""Tests de la logique sans base de données ni LLM : découpage, recherche, dates, tools.

Lancement : cd backend && python -m pytest
"""

import json
from datetime import date

from src.llm.chatbot import corriger_arguments
from src.llm.prompts import annoter_dates
from src.rag.chunking import chunk_document, split_paragraphs
from src.rag.retriever import build_keyword_query
from src.tools import cinema_tools

MERCREDI = date(2026, 11, 25)


# --- Découpage des documents -----------------------------------------------

def test_un_chunk_par_section():
    texte = "# Doc\n\n## Film A\n\nRésumé A.\n\n## Film B\n\nRésumé B."
    chunks = chunk_document(texte, "doc.md")
    assert [c["titre"] for c in chunks] == ["Film A", "Film B"]
    assert chunks[0]["contenu"].startswith("Doc — Film A")


def test_chevauchement_entre_chunks():
    paragraphes = "\n\n".join(["a" * 30, "b" * 30, "c" * 30])
    morceaux = split_paragraphs(paragraphes, size=70, overlap=1)
    assert len(morceaux) == 2
    assert morceaux[1].startswith("b" * 30)  # le paragraphe b est répété


# --- Recherche par mots-clés -------------------------------------------------

def test_requete_mots_cles_sans_accents_ni_symboles():
    requete = build_keyword_query("Prix étudiant ?! ' ; DROP TABLE")
    assert requete is not None
    assert "etudiant" in requete
    assert "'" not in requete and ";" not in requete


def test_synonymes_ajoutes():
    assert "tarif" in build_keyword_query("Combien ça coûte ?")


def test_question_sans_mot_utile():
    assert build_keyword_query("? !") is None


# --- Dates relatives ------------------------------------------------------------

def test_demain_converti_en_date():
    assert "2026-11-26" in annoter_dates("Séances demain ?", MERCREDI)


def test_week_end_donne_samedi_et_dimanche():
    texte = annoter_dates("Films ce week-end ?", MERCREDI)
    assert "2026-11-28" in texte and "2026-11-29" in texte


def test_question_sans_date_inchangee():
    assert annoter_dates("Prix étudiant ?", MERCREDI) == "Prix étudiant ?"


# --- Garde-fous sur les paramètres des tools ------------------------------------

def test_filtre_horaire_retire_si_non_demande():
    args = corriger_arguments({"film": "Vitesse Max", "apres_heure": "18:00"},
                              "Vitesse Max demain ?")
    assert "apres_heure" not in args


def test_filtre_horaire_garde_pour_ce_soir():
    args = corriger_arguments({"apres_heure": "18:00"}, "Quoi ce soir ?")
    assert args["apres_heure"] == "18:00"


def test_genre_ajoute_si_oublie():
    args = corriger_arguments({"film": ""}, "Des films d'animation samedi ?")
    assert args["film"] == "Animation"


# --- Exécution des tools ---------------------------------------------------------

def test_date_invalide():
    resultat = json.loads(cinema_tools.execute_tool("trouver_seances", {"date": "demain"}))
    assert "Date invalide" in resultat["erreur"]


def test_tool_inconnu():
    resultat = json.loads(cinema_tools.execute_tool("supprimer_tout", {}))
    assert "inconnu" in resultat["erreur"]


def test_rechercher_films_avec_date_redirige(monkeypatch):
    appels = []

    def faux_trouver_seances(film=None, date=None, apres_heure=None, langue=None):
        appels.append((film, date))
        return [{"film": "Mission Banquise"}]

    monkeypatch.setitem(cinema_tools._FONCTIONS, "trouver_seances", faux_trouver_seances)
    cinema_tools.execute_tool("rechercher_films", {"film": "Animation", "date": "2026-11-28",
                                                   "parametre_inconnu": 1})
    assert appels == [("Animation", "2026-11-28")]


# --- Correction des fautes de frappe ----------------------------------------------

def test_faute_de_frappe_corrigee():
    from src.llm.orthographe import corriger
    texte, corrections = corriger("les films de commedie se soir")
    assert texte == "les films de comédie ce soir"
    assert ("commedie", "comédie") in corrections


def test_synonyme_de_genre():
    from src.llm.orthographe import corriger
    assert corriger("un film policier")[0] == "un film thriller"


def test_question_correcte_inchangee():
    from src.llm.orthographe import corriger
    question = "Quelle est la capitale de l'Australie ?"
    assert corriger(question) == (question, [])
