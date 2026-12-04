"""HTTP API for the web app. Run: uv run uvicorn sieve.api:app --reload --port 8000

A thin layer: every endpoint calls code the CLI and the evals already use (search,
the agent's tools, the rerank), so the web app can't drift from what was measured.

Design notes (JOURNAL Day 6):
* No login yet. The browser makes a random anonymous id and sends it with each request.
  Anyone holding an id can act as that user, so nothing sensitive beyond the resume the
  user chose to give is stored, and "delete my data" removes everything.
* The resume is stored only with an explicit consent flag, because judge_fit sends it to
  the LLM provider.
* Free LLM quotas are the scarcest resource, so the endpoints that call an LLM (chat,
  judge) are rate-limited per user.
* Chat history lives in server memory (short-term memory, lost on restart). It is NOT
  sent by the browser: a browser could forge tool results and slip in invented jobs.
"""

from __future__ import annotations

import re
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

import yaml

from . import agent, config, db, facts, llm, memory
from . import evaluate as E
from . import rerank as R
from . import search as S
from .extract import quote_found
from .sections import useful_text

app = FastAPI(title="Sieve API", version="0.1")

USER_ID = re.compile(r"^[a-z0-9-]{8,64}$")
LLM_CALLS_PER_HOUR = 40
SESSION_TTL_S = 2 * 3600
MAX_SESSIONS = 500


def user_id(user: str = Query(..., description="anonymous id the browser generated")) -> str:
    if not USER_ID.fullmatch(user) or user.startswith("agent-eval-"):
        raise HTTPException(400, "bad user id")
    return user


_calls: dict[str, deque] = defaultdict(deque)


def spend_llm_call(user: str) -> None:
    """Sliding one-hour window per user. 429 tells the browser to show a friendly wait."""
    q, now = _calls[user], time.time()
    while q and q[0] < now - 3600:
        q.popleft()
    if len(q) >= LLM_CALLS_PER_HOUR:
        raise HTTPException(429, "You've reached this hour's limit for AI answers. Try again later.")
    q.append(now)


# ---------------------------------------------------------------- jobs

# Display name and website domain per company slug, from companies.yaml. The domain lets
# the web app show the company's logo; the name here wins over the one stored at ingest,
# so a fixed name shows at once instead of after the next daily run.
BRANDS: dict[str, dict] = {
    c["slug"]: {"name": c.get("name"), "domain": c.get("domain")}
    for c in yaml.safe_load(config.COMPANIES_FILE.read_text(encoding="utf-8-sig"))
}


def brand(slug: str | None, fallback: str) -> tuple[str, str | None]:
    b = BRANDS.get(slug or "", {})
    return (b.get("name") or fallback).strip(), b.get("domain")


JOB_SELECT = """select j.id, j.title, j.url, j.location_raw as location, j.first_seen_at,
                       coalesce(c.name, initcap(c.slug)) as company, c.slug as company_slug, f.seniority, f.min_years,
                       f.work_mode, f.in_pool, f.source, f.evidence, d.data as details, d.verified"""
JOB_FROM = """from jobs j join companies c on c.id = j.company_id
              join job_facts f on f.job_id = j.id
              left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash"""


def job_card(r: dict) -> dict:
    """One job as the web app shows it: facts, each with its evidence."""
    company, domain = brand(r.get("company_slug"), r["company"])
    out = {"id": r["id"], "title": r["title"], "company": company, "domain": domain, "url": r["url"],
           "location": agent.short_location(r["location"], 90), "level": r["seniority"],
           "min_years": r["min_years"], "work_mode": r["work_mode"],
           "status": {True: "fits", None: "unclear", False: "set_aside"}[r["in_pool"]],
           "decided_by": r["source"], "evidence": r["evidence"],
           "first_seen": r["first_seen_at"].date().isoformat() if r.get("first_seen_at") else None}
    d, v = r.get("details") or {}, r.get("verified") or {}
    if d and v.get("eligibility"):
        out["eligibility"] = {"grad_years": d["grad_years"], "degree": d["degree"],
                              "quote": d["eligibility_quote"]}
    if d and v.get("dates"):
        out["dates"] = {"months": d["duration_months"], "start": d["start"], "quote": d["dates_quote"]}
    return out


@app.get("/api/search")
def search(q: str = "", user: str = Depends(user_id), limit: int = Query(20, ge=1, le=50)):
    """Jobs for this user, with their saved dealbreakers applied. Empty q = newest jobs."""
    with db.connect() as conn:
        prefs = memory.load(conn, user)
        levels, sql, params = memory.filters(prefs)
        if q.strip():
            text = q.strip() + "".join(" " + w for w in memory.likes(prefs))
            ids = [r["id"] for r in S.vector(conn, text, limit, levels, sql, params)]
        else:
            ids = [r["id"] for r in conn.execute(
                f"""select j.id {S.POOL_FROM} where {S.POOL_WHERE} {S.level_filter(levels)} {sql}
                    order by j.first_seen_at desc, j.id desc limit %(n)s""", {"n": limit, **params})]
        rows = {r["id"]: r for r in conn.execute(f"{JOB_SELECT} {JOB_FROM} where j.id = any(%s)", (ids,))}
    return {"jobs": [job_card(rows[i]) for i in ids if i in rows],
            "filters": [{"id": p.id, "kind": p.kind, "value": p.value, "said": p.said} for p in prefs]}


@app.get("/api/jobs/{job_id}")
def job(job_id: int):
    with db.connect() as conn:
        r = conn.execute(f"{JOB_SELECT}, j.description, j.closed_at {JOB_FROM} where j.id = %s",
                         (job_id,)).fetchone()
    if not r:
        raise HTTPException(404, "no such job")
    return {**job_card(r), "open": r["closed_at"] is None,
            "summary": useful_text(r["description"] or "", 4000)}


class JudgeIn(BaseModel):
    user: str


@app.post("/api/jobs/{job_id}/judge")
def judge(job_id: int, body: JudgeIn):
    user = user_id(body.user)
    with db.connect() as conn:
        resume = memory.resume_of(conn, user)
        if not resume:
            raise HTTPException(400, "Add your resume on the Profile page first.")
        r = conn.execute(
            """select j.id, j.title, j.description, j.location_raw as location,
                      coalesce(c.name, initcap(c.slug)) as company, d.data as details
               from jobs j join companies c on c.id = j.company_id
               left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
               where j.id = %s""", (job_id,)).fetchone()
        if not r:
            raise HTTPException(404, "no such job")
        spend_llm_call(user)
        try:
            fit, model = R.judge({"query": "", "resume": resume, "dealbreakers": {}}, r, r["details"],
                                 cache=llm.DbCache(conn))
        except llm.LLMError:
            raise HTTPException(503, "The free AI models are busy right now. Try again in a minute.")
    posting = f"{r['title']}\n{r['location'] or ''}\n{r['description'] or ''}"

    def item(x):  # each reason with whether its quotes really are in the resume / posting
        return {"point": x.point, "resume_quote": x.resume_quote, "job_quote": x.job_quote,
                "verified": bool(x.resume_quote or x.job_quote)
                and (not x.resume_quote or quote_found(x.resume_quote, resume))
                and (not x.job_quote or quote_found(x.job_quote, posting))}

    return {"verdict": fit.verdict, "reasons": [item(x) for x in fit.reasons],
            "gaps": [item(x) for x in fit.gaps], "to_check": fit.to_check, "model": model,
            "grounded": R.grounding(fit, resume, posting)}


# ---------------------------------------------------------------- the user

@app.get("/api/me")
def me(user: str = Depends(user_id)):
    with db.connect() as conn:
        row = conn.execute("select resume from users where id = %s", (user,)).fetchone()
        prefs = memory.load(conn, user)
    return {"has_resume": bool(row and row["resume"]), "resume": row["resume"] if row else None,
            "prefs": [{"id": p.id, "kind": p.kind, "value": p.value, "said": p.said} for p in prefs]}


class ResumeIn(BaseModel):
    user: str
    resume: str = Field(min_length=50, max_length=15000)
    consent: bool


@app.put("/api/me/resume")
def put_resume(body: ResumeIn):
    user = user_id(body.user)
    if not body.consent:
        raise HTTPException(400, "Please tick the consent box: your resume is sent to the AI provider.")
    with db.connect() as conn:
        memory.ensure_user(conn, user)
        conn.execute("update users set resume = %s where id = %s", (body.resume.strip(), user))
        conn.commit()
    return {"ok": True}


@app.delete("/api/me/prefs/{pref_id}")
def delete_pref(pref_id: int, user: str = Depends(user_id)):
    with db.connect() as conn:
        try:
            p = memory.forget(conn, user, pref_id)
        except memory.PrefError as e:
            raise HTTPException(404, str(e))
    return {"forgotten": {"id": p.id, "kind": p.kind, "value": p.value}}


@app.delete("/api/me")
def delete_me(user: str = Depends(user_id)):
    """Delete everything stored about this user: resume, preferences, chat traces."""
    with db.connect() as conn:
        for table in ("user_prefs", "agent_traces"):
            conn.execute(f"delete from {table} where user_id = %s", (user,))
        conn.execute("delete from users where id = %s", (user,))
        conn.commit()
    _sessions.pop(user, None)
    return {"deleted": True}


# ---------------------------------------------------------------- chat

_sessions: dict[str, tuple[agent.Session, float]] = {}


def session_for(user: str, conn, new: bool) -> agent.Session:
    now = time.time()
    for k in [k for k, (_, t) in _sessions.items() if t < now - SESSION_TTL_S]:
        del _sessions[k]
    if len(_sessions) >= MAX_SESSIONS:  # forget the least recently used conversation
        del _sessions[min(_sessions, key=lambda k: _sessions[k][1])]
    s = None if new else _sessions.get(user, (None, 0))[0]
    s = s or agent.Session(None, user)
    s.conn = conn  # a session outlives a request; the connection doesn't
    _sessions[user] = (s, now)
    return s


class ChatIn(BaseModel):
    user: str
    message: str = Field(min_length=1, max_length=2000)
    new_conversation: bool = False


@app.post("/api/chat")
def chat(body: ChatIn):
    user = user_id(body.user)
    spend_llm_call(user)
    with db.connect() as conn:
        memory.ensure_user(conn, user)
        s = session_for(user, conn, body.new_conversation)
        try:
            turn = agent.respond(s, body.message.strip())
        except llm.LLMError:
            s.history.pop()  # drop the unanswered message so the next try starts clean
            raise HTTPException(503, "The free AI models are busy right now. Try again in a minute.")
        finally:
            s.conn = None
        ids = sorted({int(i) for i in agent._CITE.findall(turn.answer)})
        rows = conn.execute(f"{JOB_SELECT} {JOB_FROM} where j.id = any(%s)", (ids,)).fetchall()
        prefs = memory.load(conn, user)
    return {"answer": turn.answer, "jobs": {r["id"]: job_card(r) for r in rows},
            "steps": turn.steps, "invented_ids": turn.invented_ids, "seconds": turn.seconds,
            "prefs": [{"id": p.id, "kind": p.kind, "value": p.value, "said": p.said} for p in prefs]}


# ---------------------------------------------------------------- numbers for the About / Evaluation pages

@app.get("/api/stats")
def stats():
    with db.connect() as conn:
        last = conn.execute(
            "select finished_at, boards_ok, jobs_seen from ingest_runs where finished_at is not null "
            "order by id desc limit 1").fetchone()
        companies = conn.execute("select count(*) as n from companies where active").fetchone()["n"]
        # companies with the most open jobs, for the landing page's "reading the boards of" strip
        top = conn.execute(
            # only companies with a stored display name: a slug like "openai" can't be
            # capitalised correctly ("Openai")
            """select c.slug, c.name, count(*) as n
               from companies c join jobs j on j.company_id = c.id
               where c.active and c.name is not null and j.closed_at is null
               group by 1, 2 order by n desc limit 40""").fetchall()
        logos = [dict(zip(("name", "domain"), brand(r["slug"], r["name"]))) for r in top]
    return {**facts.pool_stats(), "companies": companies,
            "company_names": [x["name"] for x in logos[:28]], "company_logos": logos,
            "last_ingest": last["finished_at"].isoformat() if last else None}


def parse_report(path: Path) -> dict:
    """An eval report (Markdown written by evaluate.py / agent_eval.py) as JSON."""
    lines = path.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ").strip() if lines else path.stem
    notes = [ln.lstrip("> ").replace("⚠️", "").strip() for ln in lines if ln.startswith(">")]
    text = [ln for ln in lines[1:] if ln and not ln.startswith(("|", ">", "#"))]
    table = [ln for ln in lines if ln.startswith("|")]
    cols, rows = [], []
    if len(table) >= 2:
        cols = [c.strip() for c in table[0].strip("|").split("|")]
        for ln in table[2:]:
            rows.append(dict(zip(cols, [c.strip() for c in ln.strip("|").split("|")])))
    return {"id": path.stem, "title": title, "text": text, "notes": notes, "columns": cols, "rows": rows}


@app.get("/api/eval")
def eval_reports():
    """Public reports only (made-up personas). Your private persona's numbers never leave your machine."""
    folder = E.EVAL_DIR / "public" / "reports"
    order = ["summary", "agent"]
    files = sorted(folder.glob("*.md"), key=lambda p: (order.index(p.stem) if p.stem in order else 9, p.stem))
    return {"reports": [parse_report(p) for p in files]}


@app.get("/api/health")
def health():
    return {"ok": True, "id": uuid.uuid4().hex[:6]}
