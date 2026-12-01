"""The agent's long-term memory: what a user told us they want and don't want.

Why structured, not "remember this text":
  A preference is a row with a fixed kind (level, city, exclude_word,
  exclude_company, like) and a value. That lets the code ENFORCE
  dealbreakers in SQL on every search, instead of hoping the model keeps
  re-reading a note. The model can add or remove a preference through a tool,
  but it can't skip one.

Why every preference stores `said`:
  The tool must quote the user's own words, and remember() checks the quote
  against what the user actually wrote in this conversation (same idea as
  Stage 2b's quote check). So the agent can't "remember" something the user
  never said, and the app can show "you said: ..." next to each filter.

  hard (filters):  level, city, exclude_word, exclude_company
  soft (ranking):  like  -> added to the search text, never filters anything
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import quote_found
from .rules import INDIA_PLACES
from .search import LEVELS

KINDS = ("level", "city", "exclude_word", "exclude_company", "like")


class PrefError(ValueError):
    """A preference the agent tried to save that doesn't hold up. The message goes back to the model."""


@dataclass
class Pref:
    id: int
    kind: str
    value: str
    said: str


def ensure_user(conn, user_id: str, resume: str | None = None) -> None:
    conn.execute(
        """insert into users (id, resume) values (%s, %s)
           on conflict (id) do update set resume = coalesce(excluded.resume, users.resume)""",
        (user_id, resume))
    conn.commit()


def resume_of(conn, user_id: str) -> str | None:
    row = conn.execute("select resume from users where id = %s", (user_id,)).fetchone()
    return row["resume"] if row else None


def load(conn, user_id: str) -> list[Pref]:
    return [Pref(r["id"], r["kind"], r["value"], r["said"]) for r in conn.execute(
        "select id, kind, value, said from user_prefs where user_id = %s and active order by id",
        (user_id,))]


def canonical_city(value: str) -> str:
    """'bangalore' -> 'Bengaluru' (the names the rules store), 'remote' -> 'Remote'."""
    v = value.strip().lower()
    if v in ("remote", "wfh", "work from home"):
        return "Remote"
    for city, names in INDIA_PLACES.items():
        if v == city.lower() or v in names:
            return city
    raise PrefError(f"unknown city '{value}'. Known: Remote, {', '.join(INDIA_PLACES)}")


def normalize(kind: str, value: str) -> str:
    value = " ".join(value.split())
    if kind not in KINDS:
        raise PrefError(f"kind must be one of {KINDS}")
    if not value or len(value) > 60:
        raise PrefError("value must be 1 to 60 characters")
    if kind == "level":
        if value.lower() not in ("intern", "entry"):
            raise PrefError("level must be 'intern' or 'entry'")
        return value.lower()
    if kind == "city":
        return canonical_city(value)
    return value.lower()


def add(conn, user_id: str, kind: str, value: str, said: str, user_text: str) -> Pref:
    """Save a preference, after checking the user really said it."""
    value = normalize(kind, value)
    if not said.strip() or not quote_found(said, user_text):
        raise PrefError("`said` must quote the user's own words from this conversation, exactly")
    for p in load(conn, user_id):
        if p.kind == kind and p.value == value:
            return p  # already known
    row = conn.execute(
        """insert into user_prefs (user_id, kind, value, said) values (%s, %s, %s, %s)
           returning id""", (user_id, kind, value, said.strip())).fetchone()
    conn.commit()
    return Pref(row["id"], kind, value, said.strip())


def forget(conn, user_id: str, pref_id: int) -> Pref:
    row = conn.execute(
        """update user_prefs set active = false where id = %s and user_id = %s and active
           returning id, kind, value, said""", (pref_id, user_id)).fetchone()
    conn.commit()
    if not row:
        raise PrefError(f"no active preference with id {pref_id}")
    return Pref(row["id"], row["kind"], row["value"], row["said"])


# ---------------------------------------------------------------- enforcing them

def word_regex(word: str) -> str:
    """A Postgres regex matching `word` as a whole word, case-insensitively used with ~*.
    Every non-alphanumeric character is escaped, so user text can't become regex syntax."""
    return r"\m" + re.sub(r"([^A-Za-z0-9 ])", r"\\\1", word) + r"\M"


def filters(prefs: list[Pref]) -> tuple[list[str] | None, str, dict]:
    """(levels, extra SQL, params) for search. The SQL is built only from the fixed
    snippets below; every user value travels as a query parameter."""
    levels = sorted({p.value for p in prefs if p.kind == "level"}) or None
    sql, params = "", {}
    cities = [p.value for p in prefs if p.kind == "city"]
    if cities:
        named = [c for c in cities if c != "Remote"]
        parts = ["f.india_cities && %(pref_cities)s::text[]"] if named else []
        if "Remote" in cities:
            parts.append("f.work_mode = 'remote'")
        sql += " and (" + " or ".join(parts) + ")"
        params["pref_cities"] = named
    words = [word_regex(p.value) for p in prefs if p.kind == "exclude_word"]
    if words:
        sql += " and not (j.title ~* any(%(pref_words)s::text[]))"
        params["pref_words"] = words
    companies = [p.value for p in prefs if p.kind == "exclude_company"]
    if companies:
        sql += (" and not (lower(coalesce(c.name, '')) = any(%(pref_cos)s::text[])"
                " or lower(c.slug) = any(%(pref_cos)s::text[]))")
        params["pref_cos"] = companies
    if levels:
        assert set(levels) <= set(LEVELS)
    return levels, sql, params


def likes(prefs: list[Pref]) -> list[str]:
    return [p.value for p in prefs if p.kind == "like"]


def describe(prefs: list[Pref]) -> str:
    """For the system prompt: what the model needs to know about this user's memory."""
    if not prefs:
        return "No saved preferences yet."
    return "\n".join(f'- #{p.id} {p.kind} = {p.value}   (user said: "{p.said}")' for p in prefs)
