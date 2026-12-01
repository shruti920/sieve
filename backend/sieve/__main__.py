"""Command line entry point.

    uv run python -m sieve daily       ingest -> facts -> extract -> embed (the whole daily pipeline)
    uv run python -m sieve init-db     create tables (safe to re-run)
    uv run python -m sieve copy-db     one-time copy: local database -> DATABASE_URL (Supabase)
    uv run python -m sieve ingest      pull all job boards and diff them
    uv run python -m sieve facts       rules layer: location / level facts per job
    uv run python -m sieve extract [--limit N]   LLM reads pool jobs for unclear facts (Stage 2b)
    uv run python -m sieve embed       embed pool jobs (local model, incremental)
    uv run python -m sieve search "backend intern python" [--mode keyword|vector|hybrid|all]
    uv run python -m sieve stats       what's in the database right now
    uv run python -m sieve chat [--user ID] [--resume FILE]   talk to the agent
    uv run python -m sieve eval pool PERSONA     add every system's top jobs to the label file
    uv run python -m sieve eval label PERSONA    grade jobs in the terminal (0/1/2)
    uv run python -m sieve eval run [PERSONA]    score every system against the labels
    uv run python -m sieve eval run --rerank     ... plus the LLM rerank (public personas)
    uv run python -m sieve eval agent [SCENARIO] scripted conversations with checks (agent eval)
"""

from __future__ import annotations

import argparse
import json
import sys


def cmd_init_db(_: argparse.Namespace) -> None:
    from . import db

    db.init_schema()
    print("schema ready")


def cmd_copy_db(_: argparse.Namespace) -> None:
    from . import copydb

    print(json.dumps(copydb.run(), indent=2))


def cmd_ingest(_: argparse.Namespace) -> None:
    from . import ingest

    summary = ingest.run()
    print(json.dumps(summary, indent=2))


def cmd_facts(_: argparse.Namespace) -> None:
    from . import facts

    print(json.dumps(facts.run(), indent=2))


def cmd_daily(_: argparse.Namespace) -> None:
    """The whole daily pipeline. Each step is incremental, so a quiet day is fast."""
    import os

    from . import embed, extract, facts, ingest

    steps = [("ingest", ingest.run), ("facts", facts.run)]
    if os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"):
        steps.append(("extract", extract.run))
    else:
        print("(no LLM key set: skipping extract, unclear jobs stay unclear)")
    steps.append(("embed", embed.run))  # after extract: it embeds whatever is still in the pool
    for name, step in steps:
        print(f"--- {name}")
        print(json.dumps(step(), indent=2, default=str))


def cmd_extract(args: argparse.Namespace) -> None:
    from . import extract

    print(json.dumps(extract.run(limit=args.limit), indent=2, default=str))


def cmd_embed(_: argparse.Namespace) -> None:
    from . import embed

    print(json.dumps(embed.run(), indent=2))


def cmd_search(args: argparse.Namespace) -> None:
    from .search import search

    modes = ["keyword", "vector", "hybrid"] if args.mode == "all" else [args.mode]
    for mode in modes:
        print(f"\n=== {mode} ===")
        for i, h in enumerate(search(args.query, mode, args.n), start=1):
            ranks = f"kw#{h.keyword_rank or '-'} vec#{h.vector_rank or '-'}"
            print(f"{i:>2}. {h.title[:55]:<55} {h.company[:16]:<16} {str(h.location)[:22]:<22} "
                  f"{h.seniority:<8} {ranks}")


def cmd_stats(_: argparse.Namespace) -> None:
    from . import db

    with db.connect() as conn:
        row = conn.execute(
            """select count(*) filter (where closed_at is null) as open_jobs,
                      count(*) filter (where closed_at is not null) as closed_jobs,
                      count(distinct company_id) as companies
               from jobs"""
        ).fetchone()
        print(json.dumps(row, indent=2))
        print("\nlast 5 runs:")
        for r in conn.execute(
            """select id, started_at::timestamp(0) as started, boards_ok, boards_failed,
                      jobs_seen, jobs_new, jobs_changed, jobs_unchanged, jobs_closed, jobs_reopened
               from ingest_runs order by id desc limit 5"""
        ):
            print(" ", {k: str(v) for k, v in r.items()})


def cmd_chat(args: argparse.Namespace) -> None:
    from pathlib import Path

    from . import agent, db, memory

    resume = Path(args.resume).read_text(encoding="utf-8") if args.resume else None
    with db.connect() as conn:
        db.init_schema()
        memory.ensure_user(conn, args.user, resume)
        has_resume = bool(memory.resume_of(conn, args.user))
        print(f"Sieve agent. User '{args.user}'. Type /prefs to see your saved preferences, /quit to stop.")
        if has_resume:
            print("Note: when you ask how well you fit a job, your resume is sent to the LLM provider "
                  "(Google Gemini or Groq, free tier).")
        s = agent.Session(conn, args.user)
        while True:
            try:
                text = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text in ("/quit", "/exit"):
                break
            if text == "/prefs":
                print(memory.describe(memory.load(conn, args.user)))
                continue
            if not text:
                continue
            try:
                turn = agent.respond(s, text, log=print if args.verbose else None)
            except Exception as e:  # keep the chat alive; the trace shows what failed
                print(f"(something failed: {e})")
                continue
            print("\nsieve> " + agent.render(conn, turn.answer))
            if turn.invented_ids:
                print(f"(removed {len(turn.invented_ids)} job reference(s) no tool had returned)")


def cmd_eval(args: argparse.Namespace) -> None:
    from . import evaluate

    if args.action == "agent":
        from . import agent_eval

        print(json.dumps(agent_eval.run(args.persona or None), indent=2))
        print(f"(report: {agent_eval.REPORT})")
        return
    if args.action == "pool":
        print(json.dumps(evaluate.build_pool(args.persona[0], args.depth), indent=2))
    elif args.action == "label":
        evaluate.label(args.persona[0], review_all=args.all)
    else:
        results = evaluate.run(args.persona or None, rerank=args.rerank,
                               allow_private=args.allow_private)
        for res in results:
            print()
            print(json.dumps(res["meta"]))
            print(evaluate.format_table(res["rows"]))
        if len(results) > 1:
            print(f"\n=== average over {len(results)} personas ===")
            print(evaluate.format_table(evaluate.average(results)))
            print(f"(saved to {evaluate.write_summary(results)})")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy codepage
    p = argparse.ArgumentParser(prog="sieve")
    sub = p.add_subparsers(required=True)
    sub.add_parser("init-db").set_defaults(fn=cmd_init_db)
    sub.add_parser("copy-db").set_defaults(fn=cmd_copy_db)
    sub.add_parser("ingest").set_defaults(fn=cmd_ingest)
    sub.add_parser("facts").set_defaults(fn=cmd_facts)
    sub.add_parser("daily").set_defaults(fn=cmd_daily)
    sub.add_parser("embed").set_defaults(fn=cmd_embed)
    x = sub.add_parser("extract")
    x.add_argument("--limit", type=int, help="read at most N jobs (try a few first)")
    x.set_defaults(fn=cmd_extract)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--mode", choices=["keyword", "vector", "hybrid", "all"], default="all")
    s.add_argument("-n", type=int, default=10)
    s.set_defaults(fn=cmd_search)
    sub.add_parser("stats").set_defaults(fn=cmd_stats)
    c = sub.add_parser("chat")
    c.add_argument("--user", default="me", help="whose memory to use (any short name)")
    c.add_argument("--resume", help="a text file with your resume (used by judge_fit)")
    c.add_argument("-v", "--verbose", action="store_true", help="show every tool call")
    c.set_defaults(fn=cmd_chat)
    e = sub.add_parser("eval")
    e.add_argument("action", choices=["pool", "label", "run", "agent"])
    e.add_argument("persona", nargs="*")
    e.add_argument("--depth", type=int, default=20, help="pool: top-N per system")
    e.add_argument("--all", action="store_true", help="label: also re-review human labels")
    e.add_argument("--rerank", action="store_true", help="run: also score the LLM rerank (API calls)")
    e.add_argument("--allow-private", action="store_true",
                   help="run --rerank: also send private personas' resumes to the LLM")
    e.set_defaults(fn=cmd_eval)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
