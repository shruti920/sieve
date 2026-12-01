"""Evaluation harness: is the ranking any good, measured against labels.

The idea, in three steps:

1. A *persona* is one person looking for a job: a query they'd type, their
   resume, their dealbreakers, and a *relevance guide* (how to grade a job for
   them). See eval/public/personas/example.yaml.

2. *Pooling* (the standard trick from TREC, the big search-evaluation
   competitions): we can't label all 12,000 jobs, so we run every system, take
   the top POOL_DEPTH of each, and label the union. We also add every job that
   passes the persona's level dealbreaker, so "how many good jobs exist at all"
   is known and recall can be measured. Jobs nobody labelled count as not relevant, and
   "judged@10" reports how often that assumption was needed.

3. *Metrics* per system:
     P@5      share of the top 5 that are worth showing (grade >= 1)
     nDCG@10  rewards putting the best jobs first: gain 2^grade - 1, discounted
              by log2(position + 1), divided by the best possible ordering
     R@10     share of all known good jobs that made the top 10
     judged@10 share of the top 10 that has a label at all

Labels are keyed by "ats:slug:external_id" (stable across databases, unlike our
row ids) and remember the posting's content hash, so a label on a job that has
since been edited is reported as stale.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import db
from . import search as S
from .sections import useful_text

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
FOLDERS = (EVAL_DIR / "public", EVAL_DIR / "private")  # private/ is git-ignored
POOL_DEPTH = 20
K_PRECISION, K_NDCG = 5, 10

# system name -> (search method, which persona field is the query, level filter)
# filter: ""        no level filter
#         "strict"  only jobs known to be at the persona's level   (name suffix +filter)
#         "lenient" same, plus jobs whose level is unknown          (name suffix +lenient)
_SUFFIX = {"": "", "strict": "+filter", "lenient": "+lenient"}
SYSTEMS: dict[str, tuple[str, str, str]] = {
    f"{method}/{source}{_SUFFIX[filt]}": (method, source, filt)
    for filt in ("", "strict", "lenient")
    for source in ("query", "resume")
    for method in ("keyword", "vector", "hybrid")
    if not (filt == "lenient" and source == "resume")  # keep the table readable
}
# The LLM rerank (rerank.py) judges the top rerank.DEPTH jobs of this system.
# It costs API calls, so it only runs with `eval run --rerank`.
RERANK_BASE = "vector/query+filter"
RERANK_SYSTEM = f"rerank({RERANK_BASE})"


# ---------------------------------------------------------------- files

def find_persona(pid: str) -> tuple[Path, dict]:
    for folder in FOLDERS:
        path = folder / "personas" / f"{pid}.yaml"
        if path.exists():
            return folder, yaml.safe_load(path.read_text(encoding="utf-8"))
    raise SystemExit(f"no persona '{pid}' in {', '.join(str(f / 'personas') for f in FOLDERS)}")


def all_persona_ids() -> list[str]:
    return sorted(p.stem for f in FOLDERS for p in (f / "personas").glob("*.yaml"))


def load_labels(folder: Path, pid: str) -> dict[str, dict]:
    path = folder / "labels" / f"{pid}.yaml"
    if not path.exists():
        return {}
    return {lab["key"]: lab for lab in yaml.safe_load(path.read_text(encoding="utf-8")) or []}


def save_labels(folder: Path, pid: str, labels: dict[str, dict]) -> None:
    path = folder / "labels" / f"{pid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(labels.values(), key=lambda lab: (lab["company"].lower(), lab["title"].lower()))
    header = (f"# Labels for persona '{pid}'. grade: 0/1/2 per the persona's relevance_guide.\n"
              "# by: who gave the grade ('human' or 'claude-draft'). Edit freely, or run\n"
              f"#   uv run python -m sieve eval label {pid}\n")
    path.write_text(header + yaml.safe_dump(rows, sort_keys=False, allow_unicode=True, width=100),
                    encoding="utf-8")


# ---------------------------------------------------------------- database

_INFO = """select j.id, c.ats || ':' || c.slug || ':' || j.external_id as key, j.content_hash,
                  j.title, coalesce(c.name, initcap(c.slug)) as company, j.location_raw as location,
                  j.description, j.url, j.closed_at is not null as closed
           from jobs j join companies c on c.id = j.company_id"""


def job_info_by_id(conn, ids) -> dict[int, dict]:
    return {r["id"]: r for r in conn.execute(_INFO + " where j.id = any(%s)", (list(ids),))}


def job_info_by_key(conn, keys) -> dict[str, dict]:
    return {r["key"]: r for r in conn.execute(
        _INFO + " where c.ats || ':' || c.slug || ':' || j.external_id = any(%s)", (list(keys),))}


def rank(conn, system: str, persona: dict, depth: int) -> list[int]:
    """Job ids, best first, as one system ranks them for this persona."""
    method, source, filt = SYSTEMS[system]
    text = persona[source]
    levels = list((persona.get("dealbreakers") or {}).get("levels") or []) if filt else None
    if filt == "lenient":
        levels.append("unknown")
    if method == "hybrid":
        return [h.id for h in S.hybrid(conn, text, depth, levels)]
    search = S.keyword if method == "keyword" else S.vector
    rows = search(conn, text, depth, levels)
    return [r["id"] for r in rows]


def at_persona_level(conn, persona: dict) -> list[int]:
    """Every pool job that passes the persona's level dealbreaker."""
    levels = (persona.get("dealbreakers") or {}).get("levels")
    if not levels:
        return []
    return [r["id"] for r in conn.execute(
        f"select j.id {S.POOL_FROM} where {S.POOL_WHERE} {S.level_filter(levels)}")]


# ---------------------------------------------------------------- metrics

def precision_at(grades: list[int], k: int) -> float:
    return sum(g >= 1 for g in grades[:k]) / k


def dcg(grades: list[int]) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades))


def ndcg_at(grades: list[int], all_grades: list[int], k: int) -> float:
    ideal = dcg(sorted(all_grades, reverse=True)[:k])
    return dcg(grades[:k]) / ideal if ideal else 0.0


def recall_at(grades: list[int], n_relevant: int, k: int) -> float:
    return sum(g >= 1 for g in grades[:k]) / n_relevant if n_relevant else 0.0


def score_ranking(ranked_keys: list[str], labels: dict[str, dict]) -> dict[str, float]:
    graded = {k: lab["grade"] for k, lab in labels.items() if lab.get("grade") is not None}
    grades = [graded.get(k, 0) for k in ranked_keys]  # unjudged counts as not relevant
    top = ranked_keys[:K_NDCG]
    return {
        f"P@{K_PRECISION}": precision_at(grades, K_PRECISION),
        f"nDCG@{K_NDCG}": ndcg_at(grades, list(graded.values()), K_NDCG),
        f"R@{K_NDCG}": recall_at(grades, sum(g >= 1 for g in graded.values()), K_NDCG),
        f"judged@{K_NDCG}": sum(k in graded for k in top) / len(top) if top else 0.0,
    }


# ---------------------------------------------------------------- commands

def build_pool(pid: str, depth: int = POOL_DEPTH) -> dict:
    """Add every job any system ranks in its top `depth`, plus every job at the
    persona's level, to the label file."""
    folder, persona = find_persona(pid)
    labels = load_labels(folder, pid)
    with db.connect() as conn:
        ids: set[int] = set(at_persona_level(conn, persona))
        for system in SYSTEMS:
            ids |= set(rank(conn, system, persona, depth))
        info = job_info_by_id(conn, ids)
    added = 0
    for job in info.values():
        if job["key"] not in labels:
            labels[job["key"]] = {"key": job["key"], "title": job["title"], "company": job["company"],
                                  "location": job["location"], "grade": None, "by": None,
                                  "reason": None, "content_hash": job["content_hash"]}
            added += 1
    save_labels(folder, pid, labels)
    return {"pool": len(ids), "added": added, "labels": len(labels),
            "unlabelled": sum(lab["grade"] is None for lab in labels.values())}


def show_card(job: dict, max_chars: int = 900) -> str:
    return useful_text(job["description"] or "", max_chars=max_chars)


def label(pid: str, review_all: bool = False) -> None:
    """Terminal labelling: walk through unlabelled and draft labels, one job at a time."""
    folder, persona = find_persona(pid)
    labels = load_labels(folder, pid)
    todo = [lab for lab in labels.values()
            if lab["grade"] is None or lab.get("by") != "human" or review_all]
    todo.sort(key=lambda lab: (lab["grade"] is not None, -(lab["grade"] or 0)))
    print(persona["relevance_guide"])
    with db.connect() as conn:
        info = job_info_by_key(conn, [lab["key"] for lab in todo])
    for n, lab in enumerate(todo, start=1):
        job = info.get(lab["key"])
        print("\n" + "=" * 100)
        print(f"[{n}/{len(todo)}] {lab['title']} | {lab['company']} | {lab['location']}")
        if job:
            print(job["url"] or "")
            print("-" * 100 + "\n" + show_card(job))
        else:
            print("(job no longer in the database)")
        if lab["grade"] is not None:
            print(f"\ncurrent: {lab['grade']} by {lab.get('by')}: {lab.get('reason')}")
        keep = f"Enter = keep {lab['grade']}, " if lab["grade"] is not None else ""
        answer = input(f"grade? ({keep}0/1/2, s = skip, q = save and quit) ").strip().lower()
        if answer == "q":
            break
        if answer == "s" or (answer == "" and lab["grade"] is None):
            continue
        if answer in ("0", "1", "2") and int(answer) != lab["grade"]:
            lab["grade"] = int(answer)
            lab["reason"] = input("reason (one line)? ").strip() or lab.get("reason")
        lab["by"] = "human"
        if job:
            lab["content_hash"] = job["content_hash"]
        save_labels(folder, pid, labels)  # after every answer, so Ctrl+C loses nothing
    save_labels(folder, pid, labels)


def run(pids: list[str] | None = None, rerank: bool = False,
        allow_private: bool = False, log=print) -> list[dict]:
    """Score every system for every persona that has labels; also write a Markdown report.

    rerank=True also scores the LLM rerank. It sends the persona's resume to the LLM
    provider, so private personas are skipped unless allow_private=True."""
    from . import llm
    from . import rerank as R

    results = []
    for pid in pids or all_persona_ids():
        folder, persona = find_persona(pid)
        labels = load_labels(folder, pid)
        graded = [lab for lab in labels.values() if lab.get("grade") is not None]
        if not graded:
            print(f"{pid}: no labels yet (run: eval pool {pid}, then label)")
            continue
        with db.connect() as conn:
            current = job_info_by_key(conn, [lab["key"] for lab in graded])
            # A closed job can't be retrieved any more, so it must not count as a
            # relevant job the systems "missed".
            live = {k: lab for k, lab in labels.items()
                    if k in current and not current[k]["closed"]}
            rows = []
            for system in SYSTEMS:
                ids = rank(conn, system, persona, K_NDCG)
                keys = [job["key"] for job in sorted(
                    job_info_by_id(conn, ids).values(), key=lambda job: ids.index(job["id"]))]
                rows.append({"system": system, **score_ranking(keys, live)})
            rr = None
            if rerank and (folder == FOLDERS[0] or allow_private):
                log(f"{pid}: LLM rerank of the top {R.DEPTH}...")
                judged = R.rerank(conn, persona, rank(conn, RERANK_BASE, persona, R.DEPTH),
                                  cache=llm.DbCache(conn), log=log)
                ids = [j.job_id for j in judged]
                keys = [job["key"] for job in sorted(
                    job_info_by_id(conn, ids).values(), key=lambda job: ids.index(job["id"]))]
                rows.append({"system": RERANK_SYSTEM, **score_ranking(keys, live)})
                rr = rerank_meta(judged)
            elif rerank:
                log(f"{pid}: private persona, rerank skipped (its resume would go to the LLM)")
        meta = {
            "persona": pid,
            "labels": len(graded),
            "relevant": sum(lab["grade"] >= 1 for lab in graded),
            "good_fit": sum(lab["grade"] == 2 for lab in graded),
            "by_human": sum(lab.get("by") == "human" for lab in graded),
            "stale": sum(lab["key"] in current and current[lab["key"]]["content_hash"]
                         != lab.get("content_hash") for lab in graded),
            "closed_or_gone": sum(lab["key"] not in current or current[lab["key"]]["closed"]
                                  for lab in graded),
        }
        if rr:
            meta["rerank"] = rr
        write_report(folder, meta, rows)
        results.append({"meta": meta, "rows": rows, "private": folder == FOLDERS[1]})
    return results


def rerank_meta(judged) -> dict:
    """What the rerank did: verdicts, failures, and how grounded its reasons were."""
    verdicts: dict[str, int] = {}
    for j in judged:
        v = j.fit.verdict if j.fit else "failed"
        verdicts[v] = verdicts.get(v, 0) + 1
    g = [j.grounded for j in judged if j.grounded is not None]
    models = sorted({j.model for j in judged if j.model})
    return {"verdicts": verdicts, "grounded": round(sum(g) / len(g), 3) if g else None,
            "models": models}


def average(results: list[dict]) -> list[dict]:
    """Macro-average: every persona counts equally, however many labels it has.
    A system missing for some persona (the rerank on a skipped private persona) is
    left out, so every average is over the same people."""
    names = [r["system"] for r in results[0]["rows"]]
    out = []
    for system in names:
        rows = [r for res in results for r in res["rows"] if r["system"] == system]
        if len(rows) < len(results):
            continue
        out.append({"system": system, **{m: sum(r[m] for r in rows) / len(rows)
                                         for m in rows[0] if m != "system"}})
    return out


def write_summary(results: list[dict]) -> Path:
    """Averages over all personas. Saved under private/ if any private persona is included."""
    folder = FOLDERS[1] if any(res["private"] for res in results) else FOLDERS[0]
    path = folder / "reports" / "summary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    per = "\n".join(f"- `{r['meta']['persona']}`: {r['meta']['labels']} labels, "
                    f"{r['meta']['relevant']} worth showing ({r['meta']['good_fit']} good fit), "
                    f"{r['meta']['by_human']} checked by a human" for r in results)
    path.write_text(
        f"# Eval summary: {len(results)} personas, macro-averaged\n\n"
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC.\n\n{per}\n\n"
        + format_table(average(results)) + "\n", encoding="utf-8")
    return path


def format_table(rows: list[dict]) -> str:
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(r[c] if isinstance(r[c], str) else f"{r[c]:.2f}"
                                       for c in cols) + " |")
    return "\n".join(lines)


def write_report(folder: Path, meta: dict, rows: list[dict]) -> Path:
    path = folder / "reports" / f"{meta['persona']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    warn = []
    if meta["by_human"] < meta["labels"]:
        warn.append(f"{meta['labels'] - meta['by_human']} of {meta['labels']} labels are drafts "
                    "not yet checked by a human.")
    if meta["stale"]:
        warn.append(f"{meta['stale']} labelled jobs were edited since labelling.")
    if meta.get("rerank") and meta["by_human"] < meta["labels"]:
        warn.append("The LLM rerank is scored against draft labels written by an LLM (Claude): "
                    "treat its numbers as provisional until a human checks the labels.")
    rr = meta.get("rerank")
    rr_line = (f"Rerank: verdicts {rr['verdicts']}, {rr['grounded']:.0%} of reasons grounded in "
               f"exact quotes, models {', '.join(rr['models'])}.\n\n"
               if rr and rr["grounded"] is not None else "")
    path.write_text(
        f"# Eval report: persona `{meta['persona']}`\n\n"
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
        f"{meta['labels']} labelled jobs, {meta['relevant']} worth showing "
        f"({meta['good_fit']} good fit). {meta['closed_or_gone']} labelled jobs have closed since.\n\n"
        + "".join(f"> ⚠️ {w}\n" for w in warn) + "\n" + rr_line
        + format_table(rows) + "\n",
        encoding="utf-8",
    )
    return path
