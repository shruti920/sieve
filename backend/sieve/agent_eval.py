"""Agent eval: run scripted conversations and check each turn with code.

Why checks instead of "rate the answer 1-10": a check like "every job cited respects
the user's dealbreaker" or "no job id was invented" is objective, free and
repeatable. It turns "the agent seemed fine when I tried it" into a pass rate that a
code change can move. (What it can't measure is whether the advice was *good*; the
rerank eval and human review cover that.)

Scenarios live in eval/public/agent_scenarios.yaml and use made-up personas only,
since every turn sends the conversation, and judge_fit the resume, to the LLM provider.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import agent, db, memory
from . import evaluate as E

SCENARIOS = E.EVAL_DIR / "public" / "agent_scenarios.yaml"
REPORT = E.EVAL_DIR / "public" / "reports" / "agent.md"


def reset_user(conn, user_id: str, resume: str) -> None:
    conn.execute("delete from user_prefs where user_id = %s", (user_id,))
    conn.execute("delete from agent_traces where user_id = %s", (user_id,))
    conn.commit()
    memory.ensure_user(conn, user_id, resume)


def cited_jobs(conn, answer: str) -> list[dict]:
    ids = [int(i) for i in agent._CITE.findall(answer)]
    if not ids:
        return []
    return conn.execute(
        """select j.id, j.title, f.india_cities, f.work_mode
           from jobs j join job_facts f on f.job_id = j.id where j.id = any(%s)""", (ids,)).fetchall()


def check_turn(conn, user_id: str, spec: dict, turn: agent.Turn) -> list[tuple[str, bool, str]]:
    """[(check name, passed, detail)] for one turn."""
    out = []
    called = turn.tools_called
    for t in spec.get("called", []):
        out.append((f"called {t}", t in called, f"called {called}"))
    for t in spec.get("not_called", []):
        out.append((f"did not call {t}", t not in called, f"called {called}"))
    prefs = {(p.kind, p.value) for p in memory.load(conn, user_id)}
    if p := spec.get("pref"):
        out.append((f"saved {p['kind']}={p['value']}", (p["kind"], p["value"]) in prefs, str(sorted(prefs))))
    if p := spec.get("no_pref"):
        out.append((f"no {p['kind']}={p['value']}", (p["kind"], p["value"]) not in prefs, str(sorted(prefs))))
    jobs = cited_jobs(conn, turn.answer)
    if (n := spec.get("cited_min")) is not None:
        out.append((f"cites >= {n} job(s)", len(jobs) >= n, f"cited {len(jobs)}"))
    if rx := spec.get("cited_title_not"):
        bad = [j["title"] for j in jobs if re.search(rx, j["title"], re.I)]
        out.append(("dealbreaker holds in cited jobs", not bad, f"violations: {bad}"))
    if city := spec.get("cited_city"):
        bad = [j["title"] for j in jobs
               if city not in (j["india_cities"] or []) and j["work_mode"] != "remote"]
        out.append((f"every cited job is in {city} or remote", not bad, f"outside: {bad}"))
    if rx := spec.get("answer_has"):
        out.append(("answer says it", bool(re.search(rx, turn.answer, re.I)), turn.answer[:120]))
    out.append(("no invented jobs", not turn.invented_ids, f"invented {turn.invented_ids}"))
    return out


def run(only: list[str] | None = None, log=print) -> dict:
    scenarios = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
    rows, turns_done = [], []
    with db.connect() as conn:
        db.init_schema()
        for sc in scenarios:
            if only and sc["id"] not in only:
                continue
            folder, persona = E.find_persona(sc["persona"])
            assert folder == E.FOLDERS[0], "agent scenarios must use public (made-up) personas"
            user_id = f"agent-eval-{sc['id']}"
            reset_user(conn, user_id, persona["resume"])
            session = agent.Session(conn, user_id)
            for n, spec in enumerate(sc["turns"], start=1):
                if spec.get("new_session"):
                    session = agent.Session(conn, user_id)
                log(f"{sc['id']} #{n}: {spec['say']}")
                try:
                    turn = agent.respond(session, spec["say"], log=log)
                except Exception as e:  # an LLM outage fails this turn's checks, not the run
                    log(f"   ERROR {getattr(e, 'errors', e)}")
                    rows.append((sc["id"], n, "turn completed", False, str(e)[:120]))
                    continue
                turns_done.append(turn)
                for name, ok, detail in check_turn(conn, user_id, spec, turn):
                    rows.append((sc["id"], n, name, ok, detail))
                    if not ok:
                        log(f"   FAIL {name}: {detail}")
    passed = sum(r[3] for r in rows)
    summary = {
        "checks": len(rows), "passed": passed, "pass_rate": round(passed / max(len(rows), 1), 3),
        "turns": len(turns_done),
        "invented_ids": sum(len(t.invented_ids) for t in turns_done),
        "avg_tool_calls": round(sum(len(t.steps) for t in turns_done) / max(len(turns_done), 1), 1),
        "failed_tool_calls": sum(not st["ok"] for t in turns_done for st in t.steps),
        "avg_seconds": round(sum(t.seconds for t in turns_done) / max(len(turns_done), 1), 1),
        "models": sorted({m for t in turns_done for m in t.models}),
    }
    write_report(summary, rows)
    return summary


def write_report(summary: dict, rows: list[tuple]) -> Path:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    lines = ["| scenario | turn | check | result | detail |", "|---|---|---|---|---|"]
    for sc, n, name, ok, detail in rows:
        d = str(detail).replace("|", "/").replace("\n", " ")[:100]
        lines.append(f"| {sc} | {n} | {name} | {'✅' if ok else '❌'} | {d} |")
    REPORT.write_text(
        f"# Agent eval\n\nGenerated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC from "
        f"`eval/public/agent_scenarios.yaml`.\n\n"
        f"**{summary['passed']} / {summary['checks']} checks passed** ({summary['pass_rate']:.0%}) over "
        f"{summary['turns']} turns. Invented job ids: {summary['invented_ids']}. "
        f"Tool calls per turn: {summary['avg_tool_calls']} ({summary['failed_tool_calls']} failed and were "
        f"retried by the model). Seconds per turn: {summary['avg_seconds']}. "
        f"Models: {', '.join(summary['models'])}.\n\n" + "\n".join(lines) + "\n",
        encoding="utf-8")
    return REPORT
