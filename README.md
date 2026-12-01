# Sieve

**A job-matching agent that has to justify every yes and every no, and measures whether its reasons are true.**

Every day Sieve reads thousands of real job postings from public company job boards (Greenhouse, Lever, Ashby, SmartRecruiters),
keeps them in sync as they open, change and close, and matches them to people. Each match comes with a reason, and
each rejected job with the dealbreaker that rejected it.

> 🚧 Work in progress. The evaluation report will go at the top of this README once it exists.

## Status
| Stage | State |
|---|---|
| 1. Daily ingestion with diffing (112 boards, 4 ATSs, ~12.6k jobs) | ✅ done |
| 2a. Rules layer with evidence (98.6% of jobs decided without an LLM; v2 fixes found by the eval) | ✅ done |
| 2b. LLM extraction (free Gemini/Groq, structured outputs); every fact needs a quote that code verifies | ✅ done |
| 3. Job cards + local embeddings + hybrid search (RRF) | ✅ done |
| 4. Match: filter → retrieve → rerank → explain | ✅ LLM rerank with grounded reasons, gaps and what to check |
| Agent with tools + preference memory (dealbreakers enforced in SQL, no invented jobs, own eval: 100% of checks) | ✅ done |
| 5. Evaluation harness (6 personas, ~770 labels, pooling, P@5 / nDCG@10, 16 systems incl. rerank, grounding rate) | ✅ draft labels await human check |
| Web UI (Next.js + FastAPI): landing page, job search, agent chat, judge my fit, evaluation page | ✅ done |

## Run locally
Needs Python via [uv](https://docs.astral.sh/uv/). No Docker: a local Postgres + pgvector starts automatically.
```bash
cd backend
uv sync
uv run python -m sieve daily                              # ingest -> facts -> extract -> embed
uv run python -m sieve search "backend internship python" # keyword vs vector vs hybrid
uv run python -m sieve stats
uv run python -m sieve chat --user me -v                  # talk to the agent
uv run python -m sieve eval run                           # score every system against labels
uv run python -m sieve eval run --rerank                  # ... plus the LLM rerank (needs a key)
uv run python -m sieve eval agent                         # scripted conversations with checks
uv run pytest -q
```
Web app: run the API (`uv run uvicorn sieve.api:app --port 8000` in `backend`), then `npm install` and `npm run dev -- --port 3001` in `frontend`, and open http://localhost:3001.
LLM steps need a free key: copy `.env.example` to `.env` and set `GEMINI_API_KEY` and/or `GROQ_API_KEY`.
To use Supabase instead of the local database, set `DATABASE_URL` there and run `uv run python -m sieve copy-db` once.

## Docs
- [docs/JOURNAL.md](docs/JOURNAL.md): every design decision, and why.
