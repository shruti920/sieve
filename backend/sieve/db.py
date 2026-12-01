"""Database connection.

Two modes, same SQL:
  * DATABASE_URL set   -> connect to it (Supabase in production).
  * DATABASE_URL empty -> start a local Postgres + pgvector with `pgserver`
                          (no Docker needed) and keep its files in backend/.pgdata.
"""

from __future__ import annotations

import re
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import config

_local_server = None  # keep a reference so the local server stays up while we run


def database_url() -> str:
    global _local_server
    if config.DATABASE_URL:
        return config.DATABASE_URL
    import pgserver  # imported lazily: not needed when using Supabase

    if _local_server is None:
        _local_server = pgserver.get_server(config.LOCAL_PGDATA)
    try:
        return _local_server.get_uri()
    except AssertionError:
        _local_server = pgserver.get_server(config.LOCAL_PGDATA)
        return _local_server.get_uri()


def _forget_local_server() -> None:
    global _local_server
    _local_server = None


def connect() -> psycopg.Connection:
    """Open a connection that returns rows as dicts ({'title': ...})."""
    url = database_url()
    try:
        return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)
    except psycopg.OperationalError as e:
        if not config.DATABASE_URL:
            # The local Postgres is shared by every Sieve process. When the last of them
            # exits it stops, and the next one starts it again on a NEW port, so a
            # long-running process (the API) holds a stale address. Ask pgserver again and
            # retry once (found in the web UI, Day 6). Supabase never moves, so no retry there.
            _forget_local_server()
            url = database_url()
            try:
                return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)
            except psycopg.OperationalError as e2:
                e = e2
        # libpq error messages can quote pieces of a malformed URL, password included
        # (it happened: JOURNAL Day 4). Never let a secret reach a log or a terminal.
        raise psycopg.OperationalError(redact(str(e), url)) from None


def redact(message: str, url: str) -> str:
    """Mask every run of 4+ characters of `message` that also appears in the URL's password."""
    m = re.match(r"[a-z]+://[^:/@]*:(.*)@[^@]*$", url)
    secret = m.group(1) if m else ""
    if len(secret) < 4:
        return message
    out, i = [], 0
    while i < len(message):
        j = i + 4
        if message[i:j] in secret:
            while j < len(message) and message[i:j + 1] in secret:
                j += 1
            out.append("***")
            i = j
        else:
            out.append(message[i])
            i += 1
    return "".join(out)


def init_schema() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(sql)
