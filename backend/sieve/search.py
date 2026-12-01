"""Three ways to find jobs for a query, so we can *compare* them later.

keyword  Postgres full-text search: matches words (with stemming:
         "engineers" ~ "engineer"). Precise on exact terms like "Go" or "Kafka";
         blind to meaning ("ML" vs "machine learning").
vector   Embedding similarity: matches meaning, even with no shared words.
         Weaker on exact names, numbers and rare terms.
hybrid   Both, merged with Reciprocal Rank Fusion (RRF):
             score(job) = sum over lists of 1 / (K + rank in that list)
         Uses only *ranks*, not raw scores, which matters because keyword
         scores and cosine similarities are on totally different scales.
         A job near the top of both lists wins; a job in only one can still place.

All three search only the target pool (in_pool true, or unclear).
Pass `levels` (["intern"], ["entry"] or both) to apply a person's level
dealbreaker as a hard SQL filter (see level_filter).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import db
from .embed import embed_query

RRF_K = 60          # standard value from the original RRF paper (Cormack et al., 2009)
CANDIDATES = 50     # how deep each list goes before fusing

POOL_WHERE = "f.in_pool is not false and j.closed_at is null"
HIT_SELECT = """select j.id, j.title, coalesce(c.name, initcap(c.slug)) as company,
                    j.location_raw as location, f.seniority, f.min_years"""
POOL_FROM = """from jobs j join companies c on c.id = j.company_id
           join job_facts f on f.job_id = j.id"""


LEVELS = ("intern", "entry", "unknown")

# What each level means in terms of the facts the rules stored:
#   intern  the job is an internship
#   entry   not an internship, and the rules decided its level fits: an "entry" /
#           "junior" / "SDE 1" title, or a plain title asking for at most 2 years
_LEVEL_SQL = {
    "intern": "f.seniority = 'intern'",
    "entry": "(f.seniority in ('entry', 'unknown') and f.level_fit and f.seniority <> 'intern')",
    # opt-in: also keep jobs the rules could not place (plain title, no years).
    # Lenient on purpose; the eval measures what that costs and gains.
    "unknown": "f.level_fit is null",
}


def level_filter(levels: list[str] | None) -> str:
    """Extra WHERE clause for a level dealbreaker. By default jobs whose level is
    unknown are left out: a dealbreaker is a promise, so "not sure" must not slip
    through. Add "unknown" to `levels` to keep them (the lenient variant).
    Built only from the fixed snippets above, never from user text."""
    if not levels:
        return ""
    unknown = set(levels) - set(LEVELS)
    if unknown:
        raise ValueError(f"unknown level(s) {sorted(unknown)}; use {LEVELS}")
    return " and (" + " or ".join(_LEVEL_SQL[lv] for lv in LEVELS if lv in levels) + ")"


@dataclass
class Hit:
    id: int
    title: str
    company: str
    location: str | None
    seniority: str
    min_years: int | None
    score: float
    keyword_rank: int | None = None
    vector_rank: int | None = None


def keyword(conn, query: str, limit: int = CANDIDATES, levels: list[str] | None = None) -> list[dict]:
    # plainto_tsquery ANDs every word: a long query ("backend intern who knows
    # python, sql and react") would need ALL words in one job and return nothing.
    # Swapping & for | makes it OR, and ts_rank_cd then rewards jobs matching more words.
    return conn.execute(
        f"""with q as (select nullif(replace(plainto_tsquery('english', %(q)s)::text, '&', '|'), '')
                              ::tsquery as tsq)
            {HIT_SELECT}, ts_rank_cd(j.search, q.tsq) as score
            {POOL_FROM}, q
            where {POOL_WHERE} and j.search @@ q.tsq {level_filter(levels)}
            order by score desc, j.id limit %(n)s""",
        {"q": query, "n": limit},
    ).fetchall()


def vector(conn, query: str, limit: int = CANDIDATES, levels: list[str] | None = None,
           extra_sql: str = "", extra_params: dict | None = None) -> list[dict]:
    """extra_sql / extra_params: more filters, e.g. a user's saved dealbreakers
    (memory.filters). The SQL must come from fixed snippets; values go in params."""
    from pgvector.psycopg import register_vector

    register_vector(conn)
    # <=> is pgvector's cosine *distance* (0 = same direction). similarity = 1 - distance.
    return conn.execute(
        f"""{HIT_SELECT}, 1 - (e.embedding <=> %(v)s) as score
            {POOL_FROM} join job_embeddings e on e.job_id = j.id
            where {POOL_WHERE} {level_filter(levels)} {extra_sql}
            order by e.embedding <=> %(v)s, j.id limit %(n)s""",
        {"v": embed_query(query), "n": limit, **(extra_params or {})},
    ).fetchall()


def hybrid(conn, query: str, limit: int = CANDIDATES, levels: list[str] | None = None) -> list[Hit]:
    kw, vec = keyword(conn, query, levels=levels), vector(conn, query, levels=levels)
    fused: dict[int, Hit] = {}
    for name, rows in (("keyword", kw), ("vector", vec)):
        for rank, r in enumerate(rows, start=1):
            h = fused.setdefault(r["id"], Hit(**{k: r[k] for k in (
                "id", "title", "company", "location", "seniority", "min_years")}, score=0.0))
            h.score += 1 / (RRF_K + rank)
            setattr(h, f"{name}_rank", rank)
    return sorted(fused.values(), key=lambda h: (-h.score, h.id))[:limit]


def search(query: str, mode: str = "hybrid", limit: int = 10) -> list[Hit]:
    with db.connect() as conn:
        if mode == "hybrid":
            return hybrid(conn, query, limit)
        rows = keyword(conn, query, limit) if mode == "keyword" else vector(conn, query, limit)
        return [Hit(**{k: r[k] for k in ("id", "title", "company", "location", "seniority",
                                          "min_years")}, score=float(r["score"]),
                    **{f"{mode}_rank": i}) for i, r in enumerate(rows, start=1)]
