"""Évaluation automatique du chatbot à travers l'API.

Pour chaque question du fichier questions.json, on appelle POST /chat et on
vérifie :
- le type de réponse attendu : "rag" (documents), "tool" (base de données)
  ou "refus" (hors sujet / information absente) ;
- le bon tool, si un tool est attendu ;
- la présence de mots attendus dans la réponse (exactitude) ;
- l'absence de mots interdits (hallucinations connues, jargon interne comme « tool ») ;
- le temps de réponse.

Lancement (API démarrée) :
    python evaluation/evaluer.py                 # chatbot complet (agent)
    python evaluation/evaluer.py --baseline      # même LLM seul, sans RAG ni tools
    API_URL=http://IP:8000 python evaluation/evaluer.py
Résultats : evaluation/resultats.csv, resultats_baseline.csv et traces.jsonl
(trace complète de la boucle d'agent pour chaque question)
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

import requests

API_URL = os.getenv("API_URL", "http://localhost:8000")
# Baseline : appel direct au LLM (Ollama), sans passer par le chatbot
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")
DOSSIER = Path(__file__).parent
REFUS = ("je ne peux répondre qu'aux questions", "je n'ai pas cette information")
# Jargon interne qui ne doit jamais apparaître dans une réponse à un client
JARGON = ("tool", "outil", "trouver_seances", "rechercher_films", "infos_salles", "extrait")


BASELINE_PROMPT = ("Tu es l'assistant du cinéma Le Lumière à Marseille. Réponds en français, "
                   "brièvement. Si tu ne sais pas, dis « Je n'ai pas cette information. »")


def noter(cas: dict, reponse: str, tools: list[str], duree: float, usage: dict) -> dict:
    """Note une réponse avec les mêmes critères pour l'agent et pour la baseline."""
    texte = reponse.lower()
    a_refuse = any(phrase in texte for phrase in REFUS)
    if cas["type"] == "refus":
        bon_type = a_refuse
    elif cas["type"] == "tool":
        bon_type = cas.get("tool", "") in tools and not a_refuse
    else:  # rag
        bon_type = not a_refuse
    # Un mot attendu peut avoir des variantes séparées par « | » (ex. "4,5|4.5")
    mots_ok = all(any(variante.lower() in texte for variante in mot.split("|"))
                  for mot in cas.get("mots", []))
    interdits = list(cas.get("interdits", [])) + list(JARGON)
    interdits_ok = not any(mot.lower() in texte for mot in interdits)

    return {
        "question": cas["question"],
        "type": cas["type"],
        "tools": ",".join(tools),
        "bon_type": bon_type,
        "exact": mots_ok,
        "sans_hallucination": interdits_ok,
        "reussi": bon_type and mots_ok and interdits_ok,
        "duree_s": round(duree, 1),
        "appels_llm": usage.get("appels_llm", 0),
        "tokens": usage.get("tokens_prompt", 0) + usage.get("tokens_reponse", 0),
        "reponse": reponse.replace("\n", " ")[:200],
    }


def evaluer_agent(cas: dict, fichier_traces) -> dict:
    """Pose la question au chatbot complet (API : RAG + tools + contrôles)."""
    debut = time.time()
    reponse = requests.post(f"{API_URL}/chat", timeout=600, json={
        "user_id": "evaluation", "message": cas["question"]}).json()
    duree = time.time() - debut
    fichier_traces.write(json.dumps({"question": cas["question"], "reponse": reponse["reponse"],
                                     "trace": reponse.get("trace", []),
                                     "usage": reponse.get("usage", {})},
                                    ensure_ascii=False) + "\n")
    return noter(cas, reponse["reponse"], reponse["tools_utilises"], duree,
                 reponse.get("usage", {}))


def evaluer_baseline(cas: dict) -> dict:
    """Baseline : le même LLM, seul, sans RAG, sans tools et sans contrôles."""
    debut = time.time()
    data = requests.post(f"{OLLAMA_URL}/api/chat", timeout=600, json={
        "model": LLM_MODEL, "stream": False, "options": {"temperature": 0.2},
        "messages": [{"role": "system", "content": BASELINE_PROMPT},
                     {"role": "user", "content": cas["question"]}]}).json()
    duree = time.time() - debut
    usage = {"appels_llm": 1, "tokens_prompt": data.get("prompt_eval_count", 0),
             "tokens_reponse": data.get("eval_count", 0)}
    return noter(cas, data["message"]["content"], [], duree, usage)


def main() -> None:
    """Évalue les 28 questions (agent ou baseline) et écrit les résultats."""
    baseline = "--baseline" in sys.argv
    nom = "baseline" if baseline else "agent"
    cas_de_test = json.loads((DOSSIER / "questions.json").read_text(encoding="utf-8"))
    resultats = []
    with open(DOSSIER / "traces.jsonl", "a" if baseline else "w", encoding="utf-8") as traces:
        for cas in cas_de_test:
            resultat = evaluer_baseline(cas) if baseline else evaluer_agent(cas, traces)
            resultats.append(resultat)
            statut = "OK " if resultat["reussi"] else "KO "
            print(f"{statut} [{cas['type']:5}] {resultat['duree_s']:5.1f}s  {cas['question']}")
            if not resultat["reussi"]:
                print(f"      -> {resultat['reponse']}")

    if not baseline:  # nettoyage : on supprime les conversations de test
        requests.delete(f"{API_URL}/conversations/evaluation", timeout=30)

    sortie = "resultats_baseline.csv" if baseline else "resultats.csv"
    with open(DOSSIER / sortie, "w", newline="", encoding="utf-8") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=list(resultats[0].keys()))
        writer.writeheader()
        writer.writerows(resultats)

    print(f"\n=== Résumé ({nom}) ===")
    for type_ in ("rag", "tool", "refus"):
        sous_ensemble = [r for r in resultats if r["type"] == type_]
        reussis = sum(r["reussi"] for r in sous_ensemble)
        print(f"{type_:6}: {reussis}/{len(sous_ensemble)}")
    total = sum(r["reussi"] for r in resultats)
    duree_moyenne = sum(r["duree_s"] for r in resultats) / len(resultats)
    tokens_moyens = sum(r["tokens"] for r in resultats) / len(resultats)
    appels = sum(r["appels_llm"] for r in resultats) / len(resultats)
    print(f"TOTAL : {total}/{len(resultats)}  |  temps moyen : {duree_moyenne:.1f} s  |  "
          f"{appels:.1f} appels LLM et {tokens_moyens:.0f} tokens par question  |  "
          "coût 0 € (modèle local)")


if __name__ == "__main__":
    main()
