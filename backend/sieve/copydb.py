"""One-time copy of the local database (backend/.pgdata) to DATABASE_URL (Supabase).

Why copy instead of re-ingesting into Supabase: the local database holds history
that can't be fetched again (when each job was first seen, closed jobs, every
daily run), plus the paid-for-in-quota LLM answers. Re-ingesting would start
that history from zero.

How: Postgres COPY, streamed table by table from one server to the other. It
copies rows as fast as the network allows, with no Python objects in
between. Tables go in foreign-key order (companies before jobs before facts).
COPY keeps the original ids, so afterwards each id sequence is moved past the
highest id, otherwise the next insert would collide.

Refuses to run if the target already has jobs: it never overwrites data.
"""

from __future__ import annotations

import time

import psycopg

from . import config, db

TABLES = ["companies", "jobs", "job_facts", "job_embeddings", "ingest_runs",
          "llm_cache", "job_details", "users", "user_prefs", "agent_traces"]  # parents first
IDENTITY = {"companies": "id", "jobs": "id", "ingest_runs": "id", "user_prefs": "id", "agent_traces": "id"}


def run(log=print) -> dict:
    if not config.DATABASE_URL:
        raise SystemExit("Set DATABASE_URL in .env to the Supabase connection string first.")
    target_url = config.DATABASE_URL
    import pgserver

    source_url = pgserver.get_server(config.LOCAL_PGDATA).get_uri()

    db.init_schema()  # creates the tables in the target (DATABASE_URL), safe to re-run
    counts = {}
    t0 = time.perf_counter()
    with psycopg.connect(source_url) as src, db.connect() as dst:
        if dst.execute("select count(*) as n from jobs").fetchone()["n"]:
            raise SystemExit("The target already has jobs; refusing to copy over them.")
        for table in TABLES:
            cols = [r[0] for r in src.execute(
                """select column_name from information_schema.columns
                   where table_schema = 'public' and table_name = %s
                     and is_generated = 'NEVER'   -- e.g. jobs.search: the target computes it
                   order by ordinal_position""",
                (table,))]
            collist = ", ".join(cols)
            n = 0
            with src.cursor().copy(f"copy {table} ({collist}) to stdout") as out, \
                    dst.cursor().copy(f"copy {table} ({collist}) from stdin") as into:
                for block in out:
                    into.write(block)
                    n += 1
            counts[table] = dst.execute(f"select count(*) as n from {table}").fetchone()["n"]
            log(f"  {table}: {counts[table]} rows")
        for table, col in IDENTITY.items():
            dst.execute(f"""select setval(pg_get_serial_sequence('{table}', '{col}'),
                                          coalesce((select max({col}) from {table}), 0) + 1, false)""")
    return {"copied": counts, "seconds": round(time.perf_counter() - t0, 1)}
