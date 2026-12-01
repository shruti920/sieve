"""Stage 2b: an LLM reads each pool job for the facts the rules couldn't find.

The rules (rules.py) decide 98.6% of jobs instantly. What's left is mostly
"plain title, no years stated": is "Software Engineer" at a startup open to
freshers? Only reading the posting can tell. We also ask for facts that
matter to students and that rules can't parse reliably: which graduation
years and degrees are accepted, and internship length and start date.

The key design rule: **every fact needs a quote, and we check the quote.** The
model must copy the exact words that show each fact; `verify()` looks for those
words in the posting. A fact whose quote isn't there is treated as "unclear",
never as true. That turns "the LLM said so" into "the posting says so, here's
the line", which is the evidence a person sees in the app.

Answers are stored in job_details with the job's content hash, so a job is read
once per version of its text. facts.py merges them into job_facts.
"""

from __future__ import annotations

import re
import time
import unicodedata
from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import db, llm
from .rules import Facts, set_pool

PROMPT_VERSION = 1
MAX_CHARS = 6000   # ~1,500 tokens; the average posting is ~4,400 characters


class JobRead(BaseModel):
    """What the LLM must return for one posting."""
    level: Literal["intern", "entry", "mid", "senior", "unclear"]
    level_quote: str = Field(description="exact words from the posting that show the level, or ''")
    min_years: int | None = Field(description="minimum years of experience asked for, or null")
    india: Literal["yes", "no", "unclear"]
    india_quote: str = Field(description="exact words that show where the person must live, or ''")
    grad_years: list[int] = Field(description="graduation years accepted, [] if not restricted")
    degree: str = Field(description="degree / branch / field required, as written, or ''")
    eligibility_quote: str = Field(description="exact words stating grad years or degree, or ''")
    duration_months: float | None = Field(description="internship length in months, or null")
    start: str = Field(description="internship start date as written, or ''")
    dates_quote: str = Field(description="exact words stating length or start, or ''")


SYSTEM = """You read one job posting and report facts that are written in it. You never guess.
For every fact, copy the exact words from the posting that show it into the matching *_quote
field: at most 30 words, character for character, no paraphrasing. If the posting does not say
it, answer "unclear" (or null, [], "") and leave the quote "".

level:
- intern: an internship, co-op or apprenticeship
- entry: open to freshers or new graduates, or asks for at most 2 years of experience
- mid: asks for 3 to 5 years, or says mid-level
- senior: asks for 6 or more years, or is a senior, lead or people-manager role
- unclear: the posting doesn't say how much experience is needed. Do NOT decide the level
  from the job title alone or from how hard the work sounds.
india: can someone living in India take this job?
- yes: an Indian location, or remote and open to people in India
- no: must live elsewhere ("US only", "must be based in the EU", a non-Indian office only)
- unclear: the posting doesn't say
grad_years: only if the posting restricts graduation years ("2026 or 2027 graduates" -> [2026, 2027]).
duration_months and start: only for internships."""


def prompt(job: dict) -> str:
    return (f"Title: {job['title']}\nCompany: {job['company']}\n"
            f"Location: {job['location_raw'] or 'not given'}\n"
            f"Employment type: {job['employment_type'] or 'not given'}\n\n"
            f"{(job['description'] or '')[:MAX_CHARS]}")


# ---------------------------------------------------------------- checking quotes

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                         "–": "-", "—": "-", " ": " "})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    return re.sub(r"\s+", " ", text).strip()


def quote_found(quote: str, text: str) -> bool:
    """Is the quote really in the text? Case, spacing and curly quotes don't matter.
    A quote may skip words with "..." as long as every piece is there, in order."""
    pieces = [p.strip(" .,;:-\"'") for p in re.split(r"\.\.\.|…", normalize(quote))]
    pieces = [p for p in pieces if p]
    if not pieces:
        return False
    hay, pos = normalize(text), 0
    for p in pieces:
        pos = hay.find(p, pos)
        if pos < 0:
            return False
        pos += len(p)
    return True


def verify(read: JobRead, job: dict) -> dict[str, bool]:
    # Check against exactly what the model was shown. Its header lines ("Location: ...",
    # "Employment type: Intern") come from the job board's own fields, so they count as
    # evidence too; checking only the description wrongly rejected those (Day 4).
    text = prompt(job)
    return {name: bool(q) and quote_found(q, text) for name, q in (
        ("level", read.level_quote), ("india", read.india_quote),
        ("eligibility", read.eligibility_quote), ("dates", read.dates_quote))}


# ---------------------------------------------------------------- merging into the facts

def merge(f: Facts, read: dict, verified: dict) -> bool:
    """Fill in what the rules left unclear, but only with verified answers.
    The rules' own decisions are never overridden. Returns True if anything changed."""
    changed = False
    if f.level_fit is None:
        lv, q = read["level"], read["level_quote"]
        if lv != "unclear" and verified.get("level"):
            f.seniority = lv
            if lv == "intern":
                f.employment_type = "intern"
            years = read.get("min_years")
            if f.min_years is None and years is not None and 0 <= years <= 15:  # "810 years" (a lost dash) is noise
                f.min_years = years
            # Same policy as the rules: when the years are known they decide (<= 2 fits),
            # so "2-5 years" fits even if the model calls it "mid". Senior never fits.
            if lv == "senior":
                f.level_fit = False
            elif f.min_years is not None:
                f.level_fit = f.min_years <= 2
            else:
                f.level_fit = lv in ("intern", "entry")
            f.evidence["level"] = f'LLM read: "{q}"'
            changed = True
        elif lv != "unclear":
            f.evidence["level"] += f"; LLM said '{lv}' but its quote isn't in the posting"
        else:
            f.evidence["level"] += "; the LLM found nothing either"
    if f.india_eligible is None:
        ans, q = read["india"], read["india_quote"]
        if ans != "unclear" and verified.get("india"):
            f.india_eligible = ans == "yes"
            f.evidence["location"] = f'LLM read: "{q}"'
            changed = True
    if changed:
        set_pool(f)
    return changed


# ---------------------------------------------------------------- the stage

def run(limit: int | None = None, log=print) -> dict:
    """Read every pool job that has no answer for its current text yet."""
    from . import facts

    t0 = time.perf_counter()
    db.init_schema()
    with db.connect() as conn:
        todo = conn.execute(
            """select j.id, j.title, j.location_raw, j.employment_type, j.description, j.content_hash,
                      coalesce(c.name, initcap(c.slug)) as company, f.in_pool, f.seniority
               from jobs j join companies c on c.id = j.company_id
               join job_facts f on f.job_id = j.id
               left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
                                       and d.prompt_version = %s
               where j.closed_at is null and f.in_pool is not false and d.job_id is null
               -- unclear jobs first: that's where an answer changes what people see
               order by f.in_pool is null desc, f.seniority = 'intern' desc, j.id""",
            (PROMPT_VERSION,)).fetchall()
        if limit:
            todo = todo[:limit]
        log(f"{len(todo)} jobs to read")
        done = failed = streak = 0
        by_model: dict[str, int] = {}
        for n, job in enumerate(todo, start=1):
            try:
                ans = llm.ask("extract", SYSTEM, prompt(job), JobRead)
            except llm.LLMError as e:
                failed += 1
                streak += 1
                log(f"  [{n}] failed: {e}")
                if streak >= 5:
                    log("  5 failures in a row: the providers look down, stopping (re-run later)")
                    break
                continue
            streak = 0
            read: JobRead = ans.value
            conn.execute(
                """insert into job_details (job_id, content_hash, prompt_version, provider, model,
                                            data, verified)
                   values (%s, %s, %s, %s, %s, %s, %s)
                   on conflict (job_id) do update set content_hash=excluded.content_hash,
                       prompt_version=excluded.prompt_version, provider=excluded.provider,
                       model=excluded.model, data=excluded.data, verified=excluded.verified,
                       created_at=now()""",
                (job["id"], job["content_hash"], PROMPT_VERSION, ans.provider, ans.model,
                 Jsonb(read.model_dump(mode="json")), Jsonb(verify(read, job))))
            conn.commit()  # after every job, so stopping halfway loses nothing
            done += 1
            by_model[ans.model] = by_model.get(ans.model, 0) + 1
            if n % 10 == 0:
                log(f"  [{n}/{len(todo)}] {time.perf_counter() - t0:.0f}s")
        reverified = reverify(conn)
    merged = facts.run()  # fold the new answers into job_facts
    if reverified:
        log(f"  re-checked quotes: {reverified} answers changed")
    return {"read": done, "failed": failed, "by_model": by_model,
            "seconds": round(time.perf_counter() - t0, 1), **report(), "facts": merged}


def reverify(conn) -> int:
    """Re-run the quote check on stored answers (no LLM calls), e.g. after verify() changed.
    created_at is bumped where the result changed, so facts.py merges those jobs again."""
    rows = conn.execute(
        """select d.job_id, d.data, d.verified, j.title, j.location_raw, j.employment_type,
                  j.description, coalesce(c.name, initcap(c.slug)) as company
           from job_details d join jobs j on j.id = d.job_id and j.content_hash = d.content_hash
           join companies c on c.id = j.company_id
           where d.prompt_version = %s""", (PROMPT_VERSION,)).fetchall()
    changed = 0
    for r in rows:
        v = verify(JobRead.model_validate(r["data"]), r)
        if v != r["verified"]:
            conn.execute("update job_details set verified = %s, created_at = now() where job_id = %s",
                         (Jsonb(v), r["job_id"]))
            changed += 1
    conn.commit()
    return changed


def report() -> dict:
    """How often the model gave a fact, and how often its quote checked out."""
    with db.connect() as conn:
        r = conn.execute(
            """select count(*) as jobs,
                 count(*) filter (where data->>'level' <> 'unclear') as level_given,
                 count(*) filter (where data->>'level' <> 'unclear' and (verified->>'level')::bool)
                     as level_verified,
                 count(*) filter (where data->>'india' <> 'unclear') as india_given,
                 count(*) filter (where data->>'india' <> 'unclear' and (verified->>'india')::bool)
                     as india_verified,
                 count(*) filter (where jsonb_array_length(data->'grad_years') > 0 or data->>'degree' <> '')
                     as eligibility_given,
                 count(*) filter (where (verified->>'eligibility')::bool) as eligibility_verified,
                 count(*) filter (where data->>'start' <> '' or data->>'duration_months' is not null)
                     as dates_given,
                 count(*) filter (where (verified->>'dates')::bool) as dates_verified
               from job_details where prompt_version = %s""", (PROMPT_VERSION,)).fetchone()
    return {"details": r}
