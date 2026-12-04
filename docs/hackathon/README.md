# CinéBot: hackathon submission (LLMs in Data Science, 4 December 2026)

**Team:** Mohamed Amine CHALA, Aness HEBBAR, Thibeau BUSIDANT

CinéBot answers moviegoers' questions about *Le Lumière*, a fictional cinema in Marseille: film synopses, showtimes, seats left, prices, rules and practical information. It is built around an **agent loop**: a local open-source LLM calls SQL tools, reads their observations (results or errors), revises its request, and its final answer must pass completion checks.

The project builds on an M2 Python course project (chatbot, RAG, FastAPI, Streamlit, Docker). **Added for this course:**

- an explicit **agent loop trace** returned with every answer and shown in the UI (tool calls, arguments, observations, stopping reason, checks);
- **completion checks** recorded as pass/fail, with the revision after a failure;
- a **baseline comparison** (the same LLM alone) on the same 28 questions, with quality, time, LLM calls and tokens.

## The agent loop

0. **Fix typos** (deterministic, no LLM call): words close to the cinema vocabulary are corrected ("commedie" → "comédie", "demin" → "demain"), and genre synonyms are mapped ("policier", "polar" → "thriller"). Corrections appear in the trace.
1. **Retrieve** the 6 most useful passages (hybrid: embeddings + full-text search, Reciprocal Rank Fusion).
2. **LLM decides**: answer directly, or call a tool (`trouver_seances`, `rechercher_films`, `infos_salles`).
3. **Tool runs** with parameterised SQL. The **observation** (rows, "no result", or an error message such as an invalid date) goes back to the LLM, which can revise its call.
4. **Stopping rule**: the LLM answers without a tool call, or after 3 tool rounds.
5. **Completion checks**: the answer is non-empty and contains no internal jargon ("tool", "extract"…). If a check fails, the LLM must revise its answer, and the check runs again.

Code: [backend/src/llm/chatbot.py](../../backend/src/llm/chatbot.py) (loop, trace, checks), [backend/src/tools/cinema_tools.py](../../backend/src/tools/cinema_tools.py) (tools), [backend/src/rag/retriever.py](../../backend/src/rag/retriever.py) (hybrid retrieval).

## Baseline comparison

Same model (`qwen2.5:3b` via Ollama), same 28 questions ([evaluation/questions.json](../../evaluation/questions.json)), same automatic scoring (right behaviour, expected facts present, no forbidden or invented content).

| | Baseline: same LLM alone | CinéBot agent (RAG + tools + checks) |
|---|---|---|
| Document questions | 1/16 | 15/16 |
| Database questions | 0/7 | 6/7 |
| Must-refuse questions | 2/5 | 5/5 |
| **Total** | **3/28 (11 %)** | **26/28 (93 %)** |
| Median time per question | 0.8 s | 8.4 s |
| LLM calls per question | 1.0 | 1.4 |
| Tokens per question (prompt + output) | 93 | 3,058 |
| API cost | 0 € (local model) | 0 € (local model) |

Measured on a MacBook (Apple Silicon GPU) with Ollama. The baseline invents facts ("Yes, we show *Titanic*"), answers off-topic questions ("Canberra") and follows a prompt injection (writes the requested poem). The agent is about 33 times more expensive in tokens and 10 times slower, still a few seconds per answer on a laptop. On our CPU-only cloud VM (2 vCPU) the agent takes 2–4 minutes per answer.

The two remaining agent failures: *"Le Dernier Hiver, il est bien ?"* (the model says it does not know, although the review is in the retrieved passage) and *"films interdits aux moins de 16 ans"* (the model answered from passages instead of calling the tool, and the list was incomplete). Our keyword scoring is lenient: one "passed" answer said "under 12" instead of "under 14", so 26/28 is an upper bound.

Raw results: [evaluation/resultats.csv](../../evaluation/resultats.csv) (agent), [evaluation/resultats_baseline.csv](../../evaluation/resultats_baseline.csv) (baseline). Every agent trace: [evaluation/traces.jsonl](../../evaluation/traces.jsonl).

## Loop trace: failure, revision, completion check

Real trace from the evaluation, question **"c quoi le tarif"** ("what's the price", texting style):

```text
1. retrieve        6 passages: Réductions, Tarif de base, Réservation en ligne, ...
2. LLM (round 1)   -> final answer, no tool call          stop: "no tool call"
3. check  non-empty            ok
4. check  no internal jargon   FAIL  rejected: "... je peux utiliser le tool trouver_seances.
                                     Pourriez-vous me dire le film, l'heure et la salle ?"
5. LLM revises its answer
6. check  no internal jargon   ok after revision
   final: "... le tarif plein est de 11,50 €. Pour les séances du matin, c'est 7,50 € ..."
   usage: 2 LLM calls, 3,740 tokens, 13.8 s, 0 €
```

A tool example ("séances de Vitesse Max demain"): the LLM calls `trouver_seances(film="Vitesse Max", date="2026-12-05", ...)` with a time filter the question never asked for; the code removes it (marked `corrige_par_le_code: true` in the trace), the observation returns the 14:00 showtime, the LLM answers, and both checks pass. All 28 traces are in [evaluation/traces.jsonl](../../evaluation/traces.jsonl).

## How to run (local demo)

Requirements: Docker, [Ollama](https://ollama.com) running on the host.

```bash
ollama pull qwen2.5:3b && ollama pull nomic-embed-text
cp .env.example .env
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build db backend frontend
```

- Interface: http://localhost:8501. Under each answer, open **"🔁 Boucle de l'agent (trace)"**.
- API: http://localhost:8000/docs. `POST /chat` returns `reponse`, `trace` and `usage`.

Reproduce the evaluation (API running):

```bash
python evaluation/evaluer.py              # agent: RAG + tools + checks
python evaluation/evaluer.py --baseline   # same LLM alone
cd backend && python -m pytest -q         # 27 unit tests
```

## Presentation

[slides.pdf](slides.pdf) (in French, 5–7 minutes).
