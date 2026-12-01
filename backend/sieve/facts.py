"""Apply the rules layer to the database, incrementally, then merge in LLM answers.

A job gets (re)computed only when:
  * it has no facts yet, or
  * its content changed since (content_hash differs), or
  * the rules changed (RULES_VERSION was bumped), or
  * the LLM has read it (Stage 2b, extract.py) since its facts were computed.
Same idea as ingestion: never redo work that can't have a different result.

Rules first, LLM second: the LLM only fills in what the rules left unclear, and
only with answers whose quote was found in the posting (extract.merge). Because
the LLM's answers live in their own table, bumping the rules never throws them
away: they are simply merged in again.
"""

from __future__ import annotations

import time

from psycopg.types.json import Jsonb

from . import db
from .extract import PROMPT_VERSION, merge
from .rules import RULES_VERSION, extract


def run() -> dict:
    t0 = time.perf_counter()
    db.init_schema()
    with db.connect() as conn:
        todo = conn.execute(
            """select j.id, j.title, j.location_raw, j.workplace_type, j.employment_type,
                      j.description, j.content_hash, d.data as llm_data, d.verified as llm_verified
               from jobs j
               left join job_facts f on f.job_id = j.id
               left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
                                       and d.prompt_version = %s
               where j.closed_at is null
                 and (f.job_id is null or f.content_hash <> j.content_hash
                      or f.rules_version <> %s
                      or d.created_at > f.computed_at)""",
            (PROMPT_VERSION, RULES_VERSION),
        ).fetchall()

        rows = []
        llm_used = 0
        for j in todo:
            f = extract(j["title"], j["location_raw"], j["workplace_type"],
                        j["employment_type"], j["description"])
            source = "rules"
            if j["llm_data"] and merge(f, j["llm_data"], j["llm_verified"]):
                source = "llm"
                llm_used += 1
            rows.append((j["id"], j["content_hash"], RULES_VERSION, source, f.work_mode,
                         f.employment_type, f.seniority, f.min_years, f.india_cities,
                         f.india_eligible, f.level_fit, f.in_pool, Jsonb(f.evidence)))
        with conn.cursor() as cur:
            cur.executemany(
                """insert into job_facts (job_id, content_hash, rules_version, source, work_mode,
                       employment_type, seniority, min_years, india_cities, india_eligible,
                       level_fit, in_pool, evidence)
                   values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   on conflict (job_id) do update set
                       content_hash=excluded.content_hash, rules_version=excluded.rules_version,
                       source=excluded.source, work_mode=excluded.work_mode,
                       employment_type=excluded.employment_type, seniority=excluded.seniority,
                       min_years=excluded.min_years, india_cities=excluded.india_cities,
                       india_eligible=excluded.india_eligible, level_fit=excluded.level_fit,
                       in_pool=excluded.in_pool, evidence=excluded.evidence, computed_at=now()""",
                rows,
            )
    return {"computed": len(rows), "decided_by_llm": llm_used,
            "seconds": round(time.perf_counter() - t0, 1), **pool_stats()}


def pool_stats() -> dict:
    with db.connect() as conn:
        r = conn.execute(
            """select count(*) as open_jobs,
                      count(*) filter (where f.in_pool) as in_pool,
                      count(*) filter (where f.in_pool = false) as set_aside,
                      count(*) filter (where f.in_pool is null) as unclear,
                      count(*) filter (where f.in_pool is null and f.india_eligible is null)
                          as unclear_location,
                      count(*) filter (where f.in_pool is null and f.level_fit is null)
                          as unclear_level,
                      count(*) filter (where f.in_pool and f.seniority = 'intern') as pool_interns,
                      count(*) filter (where f.source = 'llm') as llm_decided
               from jobs j join job_facts f on f.job_id = j.id
               where j.closed_at is null"""
        ).fetchone()
    # share of open jobs with a clear yes/no (rules alone, plus LLM answers once Stage 2b ran)
    r["decided_pct"] = round(100 * (r["in_pool"] + r["set_aside"]) / max(r["open_jobs"], 1), 1)
    return r
