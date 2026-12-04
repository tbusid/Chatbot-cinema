"""Orchestration : RAG + LLM + tools.

Déroulement d'une réponse :
1. RAG : on cherche les extraits de documents proches de la question et on
   les place dans le prompt système (s'ils sont assez pertinents).
2. On envoie au LLM : prompt système + historique récent + question,
   avec la liste des tools disponibles.
3. Si le LLM demande un tool, on l'exécute, on lui renvoie le résultat et
   on recommence (au plus MAX_TOOL_ROUNDS fois).
4. Quand le LLM répond par du texte, c'est la réponse finale.
"""

import json
import logging
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from src import config
from src.llm.ollama_client import chat
from src.llm.orthographe import corriger
from src.llm.prompts import INCONNU, annoter_dates, build_system_prompt
from src.rag.retriever import format_context, search
from src.tools.cinema_tools import TOOLS, execute_tool

logger = logging.getLogger(__name__)

GENRES = ["Action", "Animation", "Comédie", "Documentaire", "Drame", "Horreur",
          "Romance", "Science-fiction", "Thriller"]

# Message ajouté quand le modèle n'a pas produit de texte
RELANCE = "Réponds maintenant à ma question en français, en respectant les règles."

# Jargon interne qui ne doit jamais être montré à un client (observé en test :
# « je vais utiliser le tool trouver_seances »)
JARGON = re.compile(
    r"\btools?\b|\boutils?\b|trouver_seances|rechercher_films|infos_salles|\bextraits?\b",
    re.IGNORECASE)
REECRITURE = ("Réécris ta réponse pour un client du cinéma : donne directement les "
              "informations utiles (par exemple les tarifs), sans parler d'outil ni "
              "d'extrait, et sans poser de question.")


def _parse_arguments(arguments) -> dict:
    """Les arguments d'un tool arrivent en dict, ou parfois en texte JSON."""
    if isinstance(arguments, str):
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return {}
    return arguments or {}


def corriger_arguments(arguments: dict, question: str) -> dict:
    """Garde-fous sur les paramètres choisis par le LLM (erreurs observées en test).

    - Le modèle ajoutait apres_heure=18:00 sans raison : on ne garde un filtre
      horaire que si la question parle d'un horaire (soir, 20h, heure...).
    - Le modèle oubliait le genre (« films d'animation ce soir » -> film vide) :
      si `film` est vide et qu'un genre apparaît dans la question, on l'ajoute.
    """
    arguments = dict(arguments)
    texte = question.lower()
    if arguments.get("apres_heure") and not re.search(r"soir|heure|\d\s?h|après|apres", texte):
        del arguments["apres_heure"]
    if not arguments.get("film"):
        genre = next((g for g in GENRES if g.lower() in texte), None)
        if genre:
            arguments["film"] = genre
    return arguments


def _statut_observation(observation: str) -> str:
    """Résume le résultat d'un tool pour la trace : ok, vide ou erreur."""
    if '"erreur"' in observation:
        return "erreur"
    if "Aucun résultat" in observation:
        return "vide"
    return "ok"


def repondre(question: str, historique: list[dict]) -> dict:
    """Génère la réponse du chatbot avec une boucle d'agent.

    Boucle : le LLM choisit un tool -> le tool est exécuté -> son résultat
    (observation, éventuellement une erreur) est renvoyé au LLM, qui corrige
    sa demande ou répond. Arrêt : réponse sans appel de tool, ou MAX_TOOL_ROUNDS.
    Contrôles finaux : réponse non vide, pas de jargon interne ; en cas d'échec,
    le LLM doit corriger sa réponse.

    `historique` : messages précédents [{"role": ..., "content": ...}].
    Renvoie {"reponse", "sources", "tools_utilises", "trace", "usage"}.
    """
    debut = time.time()
    trace: list[dict] = []
    usage: dict = {}

    # 0. Fautes de frappe : « commedie » -> « comédie », « policier » -> « thriller »...
    question_lue = question
    question, corrections = corriger(question)
    if corrections:
        trace.append({"etape": "orthographe",
                      "corrections": [f"{faute} -> {correct}" for faute, correct in corrections]})

    # 1. RAG
    chunks = search(question)
    sources = [{"source": c["source"], "titre": c["titre"]} for c in chunks]
    trace.append({"etape": "recherche", "detail": f"{len(chunks)} passages retrouvés",
                  "passages": [c["titre"] for c in chunks]})

    # 2. Messages envoyés au LLM
    # Date du jour à Paris (le serveur peut être réglé sur une autre heure, ex. UTC)
    today = datetime.now(ZoneInfo(config.TIMEZONE)).date()
    system_prompt = build_system_prompt(format_context(chunks), today)
    messages = [{"role": "system", "content": system_prompt}]
    messages += [{"role": m["role"], "content": m["content"]} for m in historique]
    contenu = annoter_dates(question, today)
    if corrections:
        contenu += f"\n(Question écrite par l'utilisateur : « {question_lue} »)"
    messages.append({"role": "user", "content": contenu})

    # 3. Boucle d'agent : le LLM appelle des tools et lit leurs observations
    tools_utilises = []
    reponse = ""
    arret = f"limite de {config.MAX_TOOL_ROUNDS} tours atteinte"
    for tour in range(1, config.MAX_TOOL_ROUNDS + 1):
        message = chat(messages, tools=TOOLS, usage=usage)
        tool_calls = message.get("tool_calls")
        if not tool_calls:
            reponse = message.get("content", "").strip()
            trace.append({"etape": "llm", "tour": tour, "decision": "réponse finale"})
            arret = "le LLM répond sans appeler de tool"
            break

        trace.append({"etape": "llm", "tour": tour,
                      "decision": f"appelle {len(tool_calls)} tool(s)"})
        messages.append(message)
        for call in tool_calls:
            name = call["function"]["name"]
            demande = _parse_arguments(call["function"].get("arguments"))
            arguments = corriger_arguments(demande, question)
            logger.info("Tool appelé : %s(%s)", name, arguments)
            tools_utilises.append(name)
            observation = execute_tool(name, arguments)
            messages.append({"role": "tool", "tool_name": name, "content": observation})
            trace.append({"etape": "tool", "nom": name, "arguments": arguments,
                          "corrige_par_le_code": arguments != demande,
                          "statut": _statut_observation(observation),
                          "observation": observation[:300]})
    trace.append({"etape": "arret", "raison": arret})

    # 4. Contrôle « réponse non vide » : sinon on redemande une réponse texte, sans tools
    if reponse:
        trace.append({"etape": "controle", "nom": "réponse non vide", "resultat": "ok"})
    else:
        trace.append({"etape": "controle", "nom": "réponse non vide",
                      "resultat": "échec -> le LLM est relancé"})
        messages.append({"role": "user", "content": RELANCE})
        reponse = chat(messages, usage=usage).get("content", "").strip() or INCONNU

    # 5. Contrôle « pas de jargon interne » (« tool », « extrait »...) : sinon réécriture
    if JARGON.search(reponse):
        logger.info("Jargon interne détecté, réécriture de la réponse")
        trace.append({"etape": "controle", "nom": "pas de jargon interne",
                      "resultat": "échec -> le LLM réécrit sa réponse",
                      "reponse_rejetee": reponse[:200]})
        messages += [{"role": "assistant", "content": reponse},
                     {"role": "user", "content": REECRITURE}]
        reponse = chat(messages, usage=usage).get("content", "").strip() or INCONNU
        resultat = "échec persistant" if JARGON.search(reponse) else "ok après correction"
        trace.append({"etape": "controle", "nom": "pas de jargon interne", "resultat": resultat})
    else:
        trace.append({"etape": "controle", "nom": "pas de jargon interne", "resultat": "ok"})

    usage["duree_s"] = round(time.time() - debut, 1)
    return {"reponse": reponse, "sources": sources, "tools_utilises": tools_utilises,
            "trace": trace, "usage": usage}
