# Sieve — AI job-matching agent

**Job recommendations with evidence, persistent preferences and measurable retrieval quality.**

[Live demo](https://seive2005.webnd-iitbbs.in) · [Evaluation dashboard](https://seive2005.webnd-iitbbs.in/eval) · [Ranking report](backend/eval/public/reports/summary.md) · [Agent report](backend/eval/public/reports/agent.md)

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white) ![pgvector](https://img.shields.io/badge/pgvector-475569?style=flat-square) ![Next.js](https://img.shields.io/badge/Next.js-18181B?style=flat-square&logo=nextdotjs&logoColor=white)

## The problem

Finding a relevant job requires more than matching keywords. Sieve reads real public job postings, tracks changes and closures, and recommends jobs with reasons grounded in the posting. It also explains why jobs were set aside.

## Architecture

```mermaid
flowchart LR
    A["Public ATS boards"] --> B["Ingestion and change detection"]
    B --> C["Rules and evidence extraction"]
    C --> D[("PostgreSQL + pgvector")]
    D --> E["Keyword / vector retrieval"]
    E --> F["Ranking and reranking"]
    G["Next.js UI"] --> H["FastAPI"]
    H --> I["Agent tools"]
    I --> E
    I --> J["Preference memory"]
    J --> E
    F --> I
```

The ingestion pipeline covers 112 company boards across Greenhouse, Lever, Ashby and SmartRecruiters, with approximately 12.6k tracked jobs in the documented snapshot. Rules handle most classification decisions; LLM extraction uses structured outputs and checks supporting quotes against source text. Retrieval supports keyword and vector search, reciprocal rank fusion, and LLM reranking. Dealbreakers are applied as SQL filters.

## Evaluation — committed results

The following results are from the reports generated on **29 November 2026**, not a new benchmark run.

| Retrieval configuration | P@5 | nDCG@10 |
| --- | ---: | ---: |
| Keyword/query | 0.56 | 0.37 |
| Vector/query + filter | 0.64 | 0.61 |
| Hybrid/query + lenient filter | 0.72 | 0.51 |
| Rerank(vector/query + filter) | 0.72 | **0.72** |

The committed [ranking report](backend/eval/public/reports/summary.md) compares 16 configurations over **5 personas and 771 labels**. The labels had not yet been human-checked when this report was generated, so these are preliminary relevance estimates, not validated production performance.

The [agent evaluation](backend/eval/public/reports/agent.md) passed **33/33 scripted checks across 8 turns**, with no invented job IDs observed in that run. It tests preference memory, exclusions, explanations and job-grounded responses.

## Run locally

Prerequisites: Python with [uv](https://docs.astral.sh/uv/) and Node.js. The local PostgreSQL + pgvector database starts automatically; Docker is not required by this setup.

```bash
git clone https://github.com/shruti920/sieve.git
cd sieve/backend
uv sync
uv run python -m sieve daily
uv run python -m sieve search "backend internship python"
uv run python -m sieve stats
uv run python -m sieve chat --user me -v
```

For LLM steps, copy the repository's `.env.example` to the appropriate local environment file and configure `GEMINI_API_KEY` and/or `GROQ_API_KEY`. Never commit keys. To use Supabase instead of local PostgreSQL, set `DATABASE_URL` and run `uv run python -m sieve copy-db` against the intended development database.

Start the API from `backend/`:

```bash
uv run uvicorn sieve.api:app --port 8000
```

In another terminal, from `frontend/`:

```bash
npm ci
npm run dev -- --port 3001
```

Open http://localhost:3001. The Next.js rewrite proxies API requests to port 8000 by default; configure `SIEVE_API_URL` for a different backend.

## Reproduce the evaluations

From `backend/`:

```bash
uv run python -m sieve eval run
uv run python -m sieve eval run --rerank
uv run python -m sieve eval agent
uv run pytest -q
```

Reranking and agent evaluations require a configured LLM provider. Results can change with the job snapshot, labels and model.

## Code map

| Path | Responsibility |
| --- | --- |
| [ingest.py](backend/sieve/ingest.py), [sources/](backend/sieve/sources) | Job synchronization |
| [rules.py](backend/sieve/rules.py), [extract.py](backend/sieve/extract.py) | Classification and evidence extraction |
| [schema.sql](backend/sieve/schema.sql), [embed.py](backend/sieve/embed.py) | Storage and embeddings |
| [search.py](backend/sieve/search.py), [rerank.py](backend/sieve/rerank.py) | Retrieval and ranking |
| [agent.py](backend/sieve/agent.py), [memory.py](backend/sieve/memory.py) | Tool use and preferences |
| [evaluate.py](backend/sieve/evaluate.py), [agent_eval.py](backend/sieve/agent_eval.py) | Evaluation harness |
| [frontend/](frontend) | Next.js application |

## Next steps

Human-review relevance labels, expand evaluation coverage, measure retrieval latency and document deployment reliability. Sieve is an evolving engineering project, not a claim of perfect matching.
