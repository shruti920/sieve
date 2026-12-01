"""Daily ingestion: pull every board, then diff it against what we already have.

For each job we decide one of five outcomes:
  new        never seen before                   -> insert
  changed    seen, but content hash differs      -> update (later: re-embed, re-extract)
  unchanged  seen, same hash                     -> just bump last_seen_at
  reopened   was closed, is back                 -> clear closed_at
  closed     was open, missing from the board    -> set closed_at (never delete)

Why diff instead of "delete everything and re-insert"?
  * Later steps (embeddings, LLM extraction) are slow and cost quota. Diffing
    means we only redo that work for the few % of jobs that actually changed.
  * We keep history: when a job first appeared, when it closed.

Safety rule: if a board fails to load, we change NOTHING for that company.
Otherwise one network error would mark hundreds of live jobs as closed.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field

import httpx
import psycopg
import yaml
from psycopg.types.json import Jsonb

from . import config, db
from .sources import BoardFetchError, NormalizedJob, fetch_board

# If a board suddenly returns 0 jobs but we had at least this many open,
# assume the board is broken/moved rather than that the company stopped hiring.
SUSPICIOUS_EMPTY_THRESHOLD = 10


@dataclass
class BoardResult:
    slug: str
    ats: str
    name: str | None = None
    jobs: list[NormalizedJob] = field(default_factory=list)
    error: str | None = None


def load_companies() -> list[dict]:
    # utf-8-sig: tolerate the invisible BOM some Windows editors add at the start of files.
    return yaml.safe_load(config.COMPANIES_FILE.read_text(encoding="utf-8-sig"))


async def fetch_all(companies: list[dict]) -> list[BoardResult]:
    sem = asyncio.Semaphore(8)  # polite: at most 8 boards downloading at once

    async def one(client: httpx.AsyncClient, c: dict) -> BoardResult:
        async with sem:
            try:
                jobs = await fetch_board(client, c["ats"], c["slug"])
                return BoardResult(c["slug"], c["ats"], c.get("name"), jobs)
            except BoardFetchError as e:
                return BoardResult(c["slug"], c["ats"], c.get("name"), error=str(e))

    headers = {"User-Agent": config.USER_AGENT}
    async with httpx.AsyncClient(headers=headers, timeout=60, follow_redirects=True) as client:
        return await asyncio.gather(*(one(client, c) for c in companies))


def upsert_company(conn: psycopg.Connection, slug: str, ats: str, name: str | None = None) -> int:
    row = conn.execute(
        """insert into companies (slug, ats, name) values (%s, %s, %s)
           on conflict (ats, slug) do update set name = coalesce(excluded.name, companies.name)
           returning id""",
        (slug, ats, name),
    ).fetchone()
    return row["id"]


def sync_board(conn: psycopg.Connection, company_id: int, jobs: list[NormalizedJob]) -> Counter:
    """Apply one board's fresh job list to the database. Returns outcome counts."""
    counts: Counter = Counter()
    fresh = {j.external_id: j for j in jobs}  # dict also drops duplicate ids within a board
    existing = {
        r["external_id"]: r
        for r in conn.execute(
            "select id, external_id, content_hash, closed_at from jobs where company_id = %s",
            (company_id,),
        )
    }
    open_before = sum(1 for r in existing.values() if r["closed_at"] is None)
    if not fresh and open_before >= SUSPICIOUS_EMPTY_THRESHOLD:
        raise BoardFetchError(f"board returned 0 jobs but {open_before} were open; skipping")

    inserts, updates, touches, reopens = [], [], [], []
    for ext_id, j in fresh.items():
        old = existing.get(ext_id)
        values = (j.title, j.url, j.location_raw, j.department, j.employment_type,
                  j.workplace_type, j.description, Jsonb(j.raw), j.hash)
        if old is None:
            inserts.append((company_id, ext_id, *values))
            counts["new"] += 1
        elif old["content_hash"] != j.hash:
            updates.append((*values, old["id"]))
            counts["changed"] += 1
        else:
            (reopens if old["closed_at"] else touches).append((old["id"],))
            counts["reopened" if old["closed_at"] else "unchanged"] += 1

    gone = [(r["id"],) for ext_id, r in existing.items()
            if ext_id not in fresh and r["closed_at"] is None]
    counts["closed"] = len(gone)

    with conn.cursor() as cur:
        cur.executemany(
            """insert into jobs (company_id, external_id, title, url, location_raw, department,
                   employment_type, workplace_type, description, raw, content_hash)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            inserts,
        )
        cur.executemany(
            """update jobs set title=%s, url=%s, location_raw=%s, department=%s,
                   employment_type=%s, workplace_type=%s, description=%s, raw=%s,
                   content_hash=%s, content_changed_at=now(), last_seen_at=now(), closed_at=null
               where id=%s""",
            updates,
        )
        cur.executemany("update jobs set last_seen_at=now() where id=%s", touches)
        cur.executemany("update jobs set last_seen_at=now(), closed_at=null where id=%s", reopens)
        cur.executemany("update jobs set closed_at=now() where id=%s", gone)
    return counts


def retire_unlisted(conn: psycopg.Connection, companies: list[dict]) -> int:
    """Companies removed from companies.yaml are no longer fetched, so nothing
    would ever close their jobs. Mark them inactive and close their open jobs.
    Returns how many jobs were closed."""
    if not companies:  # an empty/broken list must never retire everything
        return 0
    listed = [f"{c['ats']}/{c['slug']}" for c in companies]
    gone = conn.execute(
        """update companies set active = false
           where active and (ats || '/' || slug) <> all(%s) returning id""",
        (listed,),
    ).fetchall()
    conn.execute(
        "update companies set active = true where not active and (ats || '/' || slug) = any(%s)",
        (listed,),
    )
    if not gone:
        return 0
    return conn.execute(
        "update jobs set closed_at = now() where closed_at is null and company_id = any(%s)",
        ([g["id"] for g in gone],),
    ).rowcount


def run() -> dict:
    t0 = time.perf_counter()
    db.init_schema()
    companies = load_companies()
    results = asyncio.run(fetch_all(companies))
    fetch_secs = time.perf_counter() - t0

    totals: Counter = Counter()
    failures: list[str] = []
    with db.connect() as conn:
        run_id = conn.execute("insert into ingest_runs default values returning id").fetchone()["id"]
        totals["closed"] += retire_unlisted(conn, companies)
        conn.commit()
        for res in results:
            # One transaction per board: a crash mid-way leaves other boards intact.
            with conn.transaction():
                company_id = upsert_company(conn, res.slug, res.ats, res.name)
                try:
                    if res.error:
                        raise BoardFetchError(res.error)
                    counts = sync_board(conn, company_id, res.jobs)
                    status = "ok"
                    totals.update(counts)
                    totals["boards_ok"] += 1
                except BoardFetchError as e:
                    status = f"error: {e}"[:500]
                    totals["boards_failed"] += 1
                    failures.append(f"{res.ats}/{res.slug}: {e}")
                conn.execute(
                    "update companies set last_fetched_at=now(), last_status=%s where id=%s",
                    (status, company_id),
                )
        seen = sum(totals[k] for k in ("new", "changed", "unchanged", "reopened"))
        conn.execute(
            """update ingest_runs set finished_at=now(), boards_ok=%s, boards_failed=%s,
                   jobs_seen=%s, jobs_new=%s, jobs_changed=%s, jobs_unchanged=%s,
                   jobs_closed=%s, jobs_reopened=%s where id=%s""",
            (totals["boards_ok"], totals["boards_failed"], seen, totals["new"], totals["changed"],
             totals["unchanged"], totals["closed"], totals["reopened"], run_id),
        )

    summary = {"run_id": run_id, "seconds_fetch": round(fetch_secs, 1),
               "seconds_total": round(time.perf_counter() - t0, 1), "jobs_seen": seen,
               **{k: totals[k] for k in ("boards_ok", "boards_failed", "new", "changed",
                                         "unchanged", "reopened", "closed")},
               "failures": failures}
    return summary
