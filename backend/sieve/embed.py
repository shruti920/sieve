"""Embeddings: turn each job card into a 384-number vector that captures meaning.

Model: BAAI/bge-small-en-v1.5 via `fastembed`.
  * free, runs on the laptop CPU (ONNX, no PyTorch needed), no rate limits
  * small (~130 MB) and strong for its size on retrieval benchmarks
  * 384 dimensions: cheap to store and compare

Incremental, like everything else: a job is (re)embedded only if it's in or
possibly in the pool AND (it has no embedding, its content changed, or the model changed).
"""

from __future__ import annotations

import time
from functools import lru_cache

import numpy as np

from . import db
from .sections import job_card

MODEL = "BAAI/bge-small-en-v1.5"
# BGE models were trained so that *queries* (not documents) start with this
# instruction. Forgetting it measurably hurts retrieval for short queries.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def model():
    from fastembed import TextEmbedding  # slow import, so only when needed

    return TextEmbedding(MODEL)


def embed_documents(texts: list[str]) -> list[np.ndarray]:
    return list(model().embed(texts, batch_size=16))


def embed_query(text: str) -> np.ndarray:
    return next(iter(model().embed([QUERY_PREFIX + text])))


def run() -> dict:
    from pgvector.psycopg import register_vector

    t0 = time.perf_counter()
    db.init_schema()
    with db.connect() as conn:
        register_vector(conn)
        todo = conn.execute(
            """select j.id, j.title, j.department, j.location_raw, j.description, j.content_hash,
                      coalesce(c.name, initcap(c.slug)) as company
               from jobs j
               join companies c on c.id = j.company_id
               join job_facts f on f.job_id = j.id
               left join job_embeddings e on e.job_id = j.id
               where j.closed_at is null
                 and f.in_pool is not false
                 and (e.job_id is null or e.content_hash <> j.content_hash or e.model <> %s)""",
            (MODEL,),
        ).fetchall()
        if todo:
            cards = [job_card(j["title"], j["company"], j["department"], j["location_raw"],
                              j["description"]) for j in todo]
            vectors = embed_documents(cards)
            with conn.cursor() as cur:
                cur.executemany(
                    """insert into job_embeddings (job_id, content_hash, model, card, embedding)
                       values (%s, %s, %s, %s, %s)
                       on conflict (job_id) do update set content_hash=excluded.content_hash,
                           model=excluded.model, card=excluded.card,
                           embedding=excluded.embedding, created_at=now()""",
                    [(j["id"], j["content_hash"], MODEL, card, vec)
                     for j, card, vec in zip(todo, cards, vectors)],
                )
        total = conn.execute("select count(*) as n from job_embeddings").fetchone()["n"]
    return {"embedded_now": len(todo), "total_embeddings": total,
            "seconds": round(time.perf_counter() - t0, 1)}
