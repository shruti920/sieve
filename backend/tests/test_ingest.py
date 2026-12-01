"""Tests for the diffing logic in sieve.ingest.sync_board.

Each test runs inside a transaction that is rolled back at the end, so the
real data in the database is never touched.
"""

import pytest

from sieve import db
from sieve.ingest import sync_board, upsert_company
from sieve.sources import BoardFetchError, NormalizedJob


def job(ext_id: str, title: str = "Backend Engineer", desc: str = "Python, SQL") -> NormalizedJob:
    return NormalizedJob(external_id=ext_id, title=title, url=None, location_raw="Bengaluru",
                         department=None, employment_type=None, workplace_type=None,
                         description=desc, raw={"id": ext_id})


@pytest.fixture
def conn():
    db.init_schema()
    with db.connect() as c:
        c.execute("begin")
        yield c
        c.rollback()


def state(conn, company_id):
    rows = conn.execute(
        "select external_id, title, closed_at is not null as closed from jobs where company_id=%s",
        (company_id,),
    ).fetchall()
    return {r["external_id"]: (r["title"], r["closed"]) for r in rows}


def test_full_lifecycle(conn):
    cid = upsert_company(conn, "test-co", "lever")

    c = sync_board(conn, cid, [job("a"), job("b")])
    assert (c["new"], c["closed"]) == (2, 0)

    # 'a' unchanged, 'b' edited, 'c' new  -> and nothing closed
    c = sync_board(conn, cid, [job("a"), job("b", title="Senior Backend Engineer"), job("c")])
    assert (c["unchanged"], c["changed"], c["new"], c["closed"]) == (1, 1, 1, 0)
    assert state(conn, cid)["b"] == ("Senior Backend Engineer", False)

    # 'c' disappears from the board -> closed, not deleted
    c = sync_board(conn, cid, [job("a"), job("b", title="Senior Backend Engineer")])
    assert c["closed"] == 1
    assert state(conn, cid)["c"] == ("Backend Engineer", True)

    # 'c' comes back -> reopened
    c = sync_board(conn, cid, [job("a"), job("b", title="Senior Backend Engineer"), job("c")])
    assert c["reopened"] == 1
    assert state(conn, cid)["c"][1] is False


def test_whitespace_and_case_do_not_count_as_changes(conn):
    cid = upsert_company(conn, "test-co", "lever")
    sync_board(conn, cid, [job("a", desc="Python,  SQL")])
    c = sync_board(conn, cid, [job("a", desc="python, sql\n")])
    assert c["unchanged"] == 1


def test_suddenly_empty_board_is_refused(conn):
    cid = upsert_company(conn, "test-co", "lever")
    sync_board(conn, cid, [job(str(i)) for i in range(12)])
    with pytest.raises(BoardFetchError):
        sync_board(conn, cid, [])
    assert not any(closed for _, closed in state(conn, cid).values())


def test_company_removed_from_list_gets_its_jobs_closed(conn):
    from sieve.ingest import retire_unlisted

    keep = upsert_company(conn, "keep-co", "lever")
    drop = upsert_company(conn, "drop-co", "lever")
    sync_board(conn, keep, [job("a")])
    sync_board(conn, drop, [job("b")])
    # only "keep-co" is listed now (plus whatever real companies exist in the DB)
    listed = [{"ats": r["ats"], "slug": r["slug"]} for r in conn.execute(
        "select ats, slug from companies where slug <> 'drop-co'")]
    retire_unlisted(conn, listed)
    assert state(conn, keep)["a"][1] is False
    assert state(conn, drop)["b"][1] is True
    assert retire_unlisted(conn, []) == 0          # empty list never retires anything


def test_small_board_may_legitimately_empty(conn):
    cid = upsert_company(conn, "test-co", "lever")
    sync_board(conn, cid, [job("a"), job("b")])
    assert sync_board(conn, cid, [])["closed"] == 2
