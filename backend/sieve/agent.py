"""The Sieve agent: a conversation that uses tools to find, explain and judge jobs.

The loop (the standard "tool-calling agent", written out, ~60 lines):
    1. send the conversation + tool descriptions to the LLM
    2. if it asks for tools: run them, append the results, go to 1
    3. if it answers in text: check the answer, return it
with a hard limit of MAX_STEPS rounds so a confused model can't loop (or spend) forever.

What makes it trustworthy rather than a chatbot (JOURNAL Day 5):
* Facts only come from tools. The prompt says so. More importantly, the answer is
  CHECKED: every job it mentions must be cited as [job:ID], and every cited id
  must have come back from a tool in this conversation. Any other id is an invented
  job. It's removed from the answer and counted in the trace (`invented_ids`).
* Dealbreakers are enforced in SQL by search_jobs (memory.filters), not by the prompt.
* Memory writes must quote the user's own words (memory.add checks it).
* Tool arguments are validated with Pydantic. A bad call gets the error back as
  the tool result, so the model can correct itself, instead of crashing the turn.
* Every turn is stored in agent_traces: each tool call, its arguments, success, time.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, ValidationError

from . import llm, memory
from . import rerank as R
from . import search as S
from .rules import INDIA_PLACES
from .sections import useful_text

MAX_STEPS = 6          # tool rounds per user message
SEARCH_LIMIT = 8       # jobs per search shown to the model (short results = fewer tokens)
KEEP_TURNS = 6         # user messages of history kept in the prompt

SYSTEM = """You are Sieve, a job-search assistant for students and new graduates in India.
You can only see jobs through your tools; you know nothing about specific jobs otherwise.

Rules:
- Every fact about a job (title, company, requirements, level, location, dates) must come from
  a tool result. Never invent jobs, companies or requirements.
- Cite every job you mention as [job:ID] with the id from a tool result, e.g. "Backend Intern
  at FamPay [job:41]". Never cite an id you didn't get from a tool.
- When the user states a LASTING preference ("I never want sales roles", "only Bengaluru",
  "I like fintech"), call remember with their exact words in `said`. Do not remember one-off
  requests ("show me more", "what about this one?").
- Saved dealbreakers are applied by search_jobs automatically. Say which filters were used
  when it matters, so the user knows why something is missing.
- When the user asks why a job is missing or rejected, use explain_set_aside: every "no" has
  a reason, and the tool gives it.
- If a tool finds nothing, say so plainly and suggest what to loosen.
- Be brief. At most 5 jobs per answer, one line each, with the reason it fits.

The user's saved preferences (long-term memory):
{prefs}
Resume on file: {resume}."""


# ---------------------------------------------------------------- tools: arguments

class SearchArgs(BaseModel):
    query: str = Field(description="what kind of job, in plain words, e.g. 'backend internship python'")


class JobArgs(BaseModel):
    job_id: int


class RememberArgs(BaseModel):
    kind: Literal["level", "city", "exclude_word", "exclude_company", "like"] = Field(
        description="level: intern|entry. city: an Indian city or Remote. exclude_word: a word "
                    "that must not be in job titles (e.g. sales). exclude_company. like: a skill "
                    "or area they prefer (soft, only affects ranking).")
    value: str
    said: str = Field(description="the user's exact words that state this preference")


class ForgetArgs(BaseModel):
    pref_id: int


class SetAsideArgs(BaseModel):
    company: str = Field(description="company name the user mentions, or '' if none")
    title_words: str = Field(description="words from the job title the user mentions, or '' if none")


@dataclass
class Session:
    """One conversation. History is short-term memory; prefs in the database are long-term."""
    conn: object
    user_id: str
    history: list[dict] = field(default_factory=list)
    seen_jobs: set[int] = field(default_factory=set)   # ids tools returned; citations must be in here

    def user_text(self) -> str:
        return "\n".join(m["content"] for m in self.history if m["role"] == "user")


# ---------------------------------------------------------------- tools: implementations

def short_location(loc: str | None, limit: int = 80) -> str:
    """Long lists ('United States / Canada / ... / India') are cut to the Indian or remote
    parts plus a count. Cutting at N characters hid 'India' from the model (Day 5)."""
    loc = re.sub(r"(,\s*)+,", ",", loc or "").strip(" ,")   # "Bengaluru, , India" -> "Bengaluru, India"
    if len(loc) <= limit:
        return loc
    parts = [p.strip() for p in re.split(r"[/;|]", loc) if p.strip()]
    keep = [p for p in parts if re.search(r"india|remote|" + "|".join(
        n for names in INDIA_PLACES.values() for n in names), p, re.I)]
    rest = len(parts) - len(keep)
    return (" / ".join(keep) or parts[0])[:limit] + (f" (+{rest} more)" if rest else "")


def _job_line(r: dict) -> dict:
    years = f", asks {r['min_years']}+ yrs" if r.get("min_years") is not None else ""
    return {"id": r["id"], "title": r["title"], "company": r["company"],
            "location": short_location(r.get("location")), "level": f"{r['seniority']}{years}"}


def search_jobs(s: Session, a: SearchArgs) -> dict:
    prefs = memory.load(s.conn, s.user_id)
    levels, sql, params = memory.filters(prefs)
    text = a.query + (" " + " ".join(memory.likes(prefs)) if memory.likes(prefs) else "")
    rows = S.vector(s.conn, text, SEARCH_LIMIT, levels, sql, params)
    s.seen_jobs.update(r["id"] for r in rows)
    applied = [f"{p.kind}={p.value}" for p in prefs if p.kind != "like"]
    return {"jobs": [_job_line(r) for r in rows],
            "filters_applied": applied or ["none saved"],
            "note": "only jobs Sieve believes are open to interns/entry-level in India or remote"}


def job_details(s: Session, a: JobArgs) -> dict:
    r = s.conn.execute(
        """select j.id, j.title, j.url, j.location_raw as location, j.description, j.closed_at,
                  coalesce(c.name, initcap(c.slug)) as company, f.seniority, f.min_years,
                  f.in_pool, f.evidence, d.data as details, d.verified
           from jobs j join companies c on c.id = j.company_id
           join job_facts f on f.job_id = j.id
           left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
           where j.id = %s""", (a.job_id,)).fetchone()
    if not r:
        return {"error": f"no job with id {a.job_id}"}
    s.seen_jobs.add(r["id"])
    out = {**_job_line(r), "url": r["url"], "open": r["closed_at"] is None,
           "in_target_pool": r["in_pool"], "evidence": r["evidence"],
           "summary": useful_text(r["description"] or "", 1200)}
    if r["details"]:
        d, v = r["details"], r["verified"] or {}
        # only facts whose quote was found in the posting (Stage 2b's check)
        if v.get("eligibility"):
            out["eligibility"] = {"grad_years": d["grad_years"], "degree": d["degree"],
                                  "quote": d["eligibility_quote"]}
        if v.get("dates"):
            out["dates"] = {"duration_months": d["duration_months"], "start": d["start"],
                            "quote": d["dates_quote"]}
    return out


def judge_fit(s: Session, a: JobArgs) -> dict:
    resume = memory.resume_of(s.conn, s.user_id)
    if not resume:
        return {"error": "no resume on file; ask the user to start the chat with --resume"}
    rows = s.conn.execute(
        """select j.id, j.title, j.description, j.location_raw as location,
                  coalesce(c.name, initcap(c.slug)) as company, d.data as details
           from jobs j join companies c on c.id = j.company_id
           left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
           where j.id = %s""", (a.job_id,)).fetchall()
    if not rows:
        return {"error": f"no job with id {a.job_id}"}
    job = rows[0]
    s.seen_jobs.add(job["id"])
    persona = {"query": "", "resume": resume, "dealbreakers": {}}
    fit, model = R.judge(persona, job, job["details"], cache=llm.DbCache(s.conn))
    posting = f"{job['title']}\n{job['location'] or ''}\n{job['description'] or ''}"
    return {"job_id": job["id"], "verdict": fit.verdict,
            "reasons": [r.point for r in fit.reasons], "gaps": [g.point for g in fit.gaps],
            "to_check": fit.to_check, "grounded": R.grounding(fit, resume, posting)}


def remember(s: Session, a: RememberArgs) -> dict:
    p = memory.add(s.conn, s.user_id, a.kind, a.value, a.said, s.user_text())
    return {"saved": {"id": p.id, "kind": p.kind, "value": p.value}}


def forget(s: Session, a: ForgetArgs) -> dict:
    p = memory.forget(s.conn, s.user_id, a.pref_id)
    return {"forgotten": {"id": p.id, "kind": p.kind, "value": p.value}}


def explain_set_aside(s: Session, a: SetAsideArgs) -> dict:
    """Why isn't this job in the results? Rules/LLM evidence, or one of the user's own filters."""
    if not a.company.strip() and not a.title_words.strip():
        return {"error": "give a company, title words, or both"}
    co = a.company.strip().lower()
    # company: a substring of the name or slug ("rubrik" matches "Rubrik Job Board").
    # title: all words must appear (AND), so "senior software engineer" means exactly that.
    params = {"co": co, "co_like": f"%{co}%", "t": a.title_words}
    where = ["j.closed_at is null"]
    if co:
        where.append("(lower(coalesce(c.name, '')) like %(co_like)s or lower(c.slug) like %(co_like)s)")
    if a.title_words.strip():
        where.append("to_tsvector('english', j.title) @@ plainto_tsquery('english', %(t)s)")
    base = f"""from jobs j join companies c on c.id = j.company_id join job_facts f on f.job_id = j.id
               where {' and '.join(where)}"""
    counts = s.conn.execute(
        f"""select count(*) as total, count(*) filter (where f.in_pool is false) as set_aside
            {base}""", params).fetchone()
    rows = s.conn.execute(
        f"""select j.id, j.title, j.location_raw as location, coalesce(c.name, initcap(c.slug)) as company,
                   f.seniority, f.min_years, f.in_pool, f.evidence
            {base} order by f.in_pool is false desc, j.id limit 5""", params).fetchall()
    if not rows:
        return {"jobs": [], "open_jobs_matching": 0, "note": "no open job matches; it may not exist here"}
    prefs = memory.load(s.conn, s.user_id)
    out = []
    for r in rows:
        s.seen_jobs.add(r["id"])
        if r["in_pool"] is False:
            why = "set aside by Sieve: " + "; ".join(f"{k}: {v}" for k, v in r["evidence"].items())
        elif (p := _blocking_pref(s.conn, r["id"], prefs)) is not None:
            why = f'hidden by your saved preference #{p.id} {p.kind}={p.value} (you said: "{p.said}")'
        elif r["in_pool"] is None:
            why = "shown, but marked unclear: " + "; ".join(f"{k}: {v}" for k, v in r["evidence"].items())
        else:
            why = "not set aside: it can appear in your results"
        out.append({**_job_line(r), "why": why[:400]})
    return {"open_jobs_matching": counts["total"], "set_aside_by_sieve": counts["set_aside"],
            "examples": out}


def _blocking_pref(conn, job_id: int, prefs: list[memory.Pref]) -> memory.Pref | None:
    """Which saved preference hides this job? Runs the real SQL filter (memory.filters)
    one preference at a time, so this can never disagree with what search_jobs does."""
    for p in prefs:
        if p.kind == "like":
            continue
        levels, sql, params = memory.filters([p])
        hit = conn.execute(
            f"select 1 {S.POOL_FROM} where j.id = %(id)s {S.level_filter(levels)} {sql}",
            {"id": job_id, **params}).fetchone()
        if hit is None:
            return p
    return None


TOOLS: dict[str, tuple[Callable, type[BaseModel], str]] = {
    "search_jobs": (search_jobs, SearchArgs,
                    "Find open jobs matching a description. The user's saved dealbreakers are applied."),
    "job_details": (job_details, JobArgs,
                    "Full facts about one job: link, level evidence, eligibility, internship dates."),
    "judge_fit": (judge_fit, JobArgs,
                  "Judge how well one job fits the user's resume: verdict, reasons, gaps, what to check."),
    "remember": (remember, RememberArgs, "Save a lasting preference the user just stated."),
    "forget": (forget, ForgetArgs, "Remove a saved preference by its id (when the user changes their mind)."),
    "explain_set_aside": (explain_set_aside, SetAsideArgs,
                          "Explain why a job the user asks about is missing from their results."),
}


def tool_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": name, "description": desc,
                                              "parameters": llm.strict_schema(args)}}
            for name, (_, args, desc) in TOOLS.items()]


def run_tool(s: Session, name: str, raw_args: str) -> tuple[dict, bool]:
    """Run one tool call. Errors become the tool's answer, so the model can fix its call."""
    if name not in TOOLS:
        return {"error": f"unknown tool {name}; tools: {list(TOOLS)}"}, False
    fn, args_model, _ = TOOLS[name]
    try:
        args = args_model.model_validate(json.loads(raw_args or "{}"))
    except (json.JSONDecodeError, ValidationError) as e:
        return {"error": f"bad arguments: {str(e)[:300]}"}, False
    try:
        result = fn(s, args)
    except memory.PrefError as e:
        return {"error": str(e)}, False
    except llm.LLMError as e:
        return {"error": f"the judge is unavailable right now ({str(e)[:100]})"}, False
    return result, "error" not in result


# ---------------------------------------------------------------- the loop

_CITE = re.compile(r"\[job:\s*(\d+)\]")


def check_citations(answer: str, seen: set[int]) -> tuple[str, list[int]]:
    """Remove citations of jobs no tool returned. Returns (clean answer, invented ids)."""
    invented = sorted({int(i) for i in _CITE.findall(answer)} - seen)
    for i in invented:
        answer = re.sub(rf"\[job:\s*{i}\]", "[unverified job removed]", answer)
    return answer, invented


def _recent(history: list[dict], turns: int) -> list[dict]:
    """The last `turns` user messages and everything after them. Cut only at a user message,
    so a tool result is never separated from the call that asked for it."""
    starts = [i for i, m in enumerate(history) if m["role"] == "user"]
    return history[starts[-turns]:] if len(starts) > turns else history


@dataclass
class Turn:
    answer: str
    steps: list[dict]
    models: list[str]
    invented_ids: list[int]
    seconds: float

    @property
    def tools_called(self) -> list[str]:
        return [st["tool"] for st in self.steps]


def respond(s: Session, user_message: str, chat=llm.chat, log=None) -> Turn:
    """Answer one user message, using tools as needed."""
    t0 = time.perf_counter()
    s.history.append({"role": "user", "content": user_message})
    prefs = memory.load(s.conn, s.user_id)
    system = SYSTEM.format(prefs=memory.describe(prefs),
                           resume="yes" if memory.resume_of(s.conn, s.user_id) else "no")
    specs = tool_specs()
    steps, models = [], []
    answer = ""
    for step in range(MAX_STEPS + 1):
        msgs = [{"role": "system", "content": system}] + _recent(s.history, KEEP_TURNS)
        last = step == MAX_STEPS
        if last:  # out of steps: no more tools, answer with what you have
            msgs.append({"role": "user", "content": "(Answer now with what the tools returned.)"})
        reply = chat("agent", msgs, None if last else specs)
        models.append(reply.model)
        s.history.append(reply.message)
        if not reply.tool_calls:
            answer = reply.message["content"]
            break
        for call in reply.tool_calls:
            name, raw = call["function"]["name"], call["function"]["arguments"]
            t = time.perf_counter()
            result, ok = run_tool(s, name, raw)
            steps.append({"tool": name, "args": raw[:300], "ok": ok,
                          "ms": round(1000 * (time.perf_counter() - t))})
            if log:
                log(f"  · {name}({raw[:80]}) {'ok' if ok else result.get('error', '')[:80]}")
            s.history.append({"role": "tool", "tool_call_id": call["id"],
                              "content": json.dumps(result, ensure_ascii=False, default=str)})
    answer, invented = check_citations(answer, s.seen_jobs)
    if s.history and s.history[-1]["role"] == "assistant":
        s.history[-1]["content"] = answer
    turn = Turn(answer, steps, models, invented, round(time.perf_counter() - t0, 1))
    s.conn.execute(
        """insert into agent_traces (user_id, user_message, answer, steps, models, invented_ids, seconds)
           values (%s, %s, %s, %s, %s, %s, %s)""",
        (s.user_id, user_message, answer, Jsonb(steps), models, invented, turn.seconds))
    s.conn.commit()
    return turn


def render(conn, answer: str) -> str:
    """For the terminal: [job:41] -> the job's title and company, with links listed below."""
    ids = sorted({int(i) for i in _CITE.findall(answer)})
    if not ids:
        return answer
    info = {r["id"]: r for r in conn.execute(
        """select j.id, j.title, j.url, coalesce(c.name, initcap(c.slug)) as company
           from jobs j join companies c on c.id = j.company_id where j.id = any(%s)""", (ids,))}
    links = "\n".join(f"  [{i}] {info[i]['title']}, {info[i]['company']}: {info[i]['url'] or ''}"
                      for i in ids if i in info)
    return _CITE.sub(lambda m: f"[{m.group(1)}]", answer) + ("\n\nLinks:\n" + links if links else "")
