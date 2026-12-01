"""Find which companies publish a public job board, and on which ATS.

We don't know which "slug" (company id) each company uses on which ATS, so we
try every slug in candidate_slugs.txt on every supported ATS and keep the ones
that answer with jobs that someone in India could take.
The result is written to sieve/sources/companies.yaml, which ingestion reads.

Run:  uv run python scripts/discover_boards.py
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

import httpx
import yaml

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "sieve" / "sources" / "companies.yaml"
HEADERS = {"User-Agent": "sieve-job-matcher/0.1 (student project)"}

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json&limit=1000",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100",
}

INDIA_OR_REMOTE = re.compile(
    # \b = word boundary, so "india" doesn't match "Indianapolis".
    r"\bindia\b|bengaluru|bangalore|gurugram|gurgaon|mumbai|pune|hyderabad|chennai|"
    r"delhi|noida|kolkata|ahmedabad|jaipur|remote",
    re.I,
)

# SmartRecruiters needs one extra request per job (to get the description), so
# we only keep its boards when they're mostly Indian, not e.g. Grab with 448
# jobs of which 4 are in India.
SMARTRECRUITERS_MIN_INDIA_SHARE = 0.25

# Slugs that answered but belong to a *different* company with the same name.
# Found by reading the company names discovery prints.
EXCLUDE = {
    ("greenhouse", "stage"),  # this is KKR's board, not Stage (the Indian OTT app)
    ("smartrecruiters", "instahyre"),  # job aggregator; junk postings ("Talent killer")
}


def load_candidates() -> list[str]:
    words = []
    for line in (HERE / "candidate_slugs.txt").read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("#"):
            words += line.split()
    return list(dict.fromkeys(words))  # de-duplicate, keep order


def summarize(ats: str, data) -> tuple[int, int, str | None]:
    """-> (total jobs, India/remote jobs, company display name if the ATS gives one)"""
    if ats == "greenhouse":
        jobs = data.get("jobs", [])
        locs = [(j.get("location") or {}).get("name", "") for j in jobs]
        name = jobs[0].get("company_name") if jobs else None
        return len(jobs), sum(bool(INDIA_OR_REMOTE.search(l)) for l in locs), name
    if ats == "lever":
        locs = []
        for j in data:
            c = j.get("categories") or {}
            locs.append(" ".join([c.get("location") or "", *(c.get("allLocations") or []),
                                  j.get("workplaceType") or ""]))
        return len(data), sum(bool(INDIA_OR_REMOTE.search(l)) for l in locs), None
    if ats == "ashby":
        jobs = data.get("jobs", [])
        locs = [f"{j.get('location', '')} "
                + " ".join(s.get("location", "") for s in j.get("secondaryLocations") or [])
                + (" remote" if j.get("isRemote") else "") for j in jobs]
        return len(jobs), sum(bool(INDIA_OR_REMOTE.search(l)) for l in locs), None
    # smartrecruiters: count from the first page (up to 100), total from totalFound
    page = data.get("content", [])
    india = sum((p.get("location") or {}).get("country") == "in" or bool((p.get("location") or {}).get("remote"))
                for p in page)
    share = india / len(page) if page else 0
    name = page[0]["company"]["name"] if page else None
    return data.get("totalFound", 0), round(share * data.get("totalFound", 0)), name


async def probe(client, sem, ats: str, slug: str):
    async with sem:
        try:
            r = await client.get(URLS[ats].format(slug=slug))
            if r.status_code != 200:
                return None
            total, india, name = summarize(ats, r.json())
        except (httpx.HTTPError, ValueError, KeyError):
            return None
    if total == 0:
        return None
    return {"slug": slug, "ats": ats, "name": name, "jobs": total, "india": india}


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    slugs = load_candidates()
    sem = asyncio.Semaphore(16)  # polite: at most 16 requests in flight
    async with httpx.AsyncClient(headers=HEADERS, timeout=20, follow_redirects=True) as client:
        found = [r for r in await asyncio.gather(*(probe(client, sem, a, s) for s in slugs for a in URLS)) if r]

    keep = []
    for r in found:
        if r["india"] == 0 or (r["ats"], r["slug"]) in EXCLUDE:
            continue
        if r["ats"] == "smartrecruiters" and r["india"] / r["jobs"] < SMARTRECRUITERS_MIN_INDIA_SHARE:
            continue
        keep.append(r)
    # A slug can answer on two ATSs (one is usually a stale old board): keep the bigger one.
    best: dict[str, dict] = {}
    for r in keep:
        if r["slug"] not in best or r["india"] > best[r["slug"]]["india"]:
            best[r["slug"]] = r
    keep = sorted(best.values(), key=lambda r: -r["india"])

    OUT.write_text(
        "# Generated by scripts/discover_boards.py from scripts/candidate_slugs.txt. Edit freely.\n"
        + yaml.safe_dump([{"slug": r["slug"], "ats": r["ats"], "name": r["name"] or r["slug"].title()}
                          for r in keep], sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    print(f"{len(slugs)} slugs tried, {len(found)} boards answered, {len(keep)} kept")
    print(f"{sum(r['jobs'] for r in keep)} jobs, ~{sum(r['india'] for r in keep)} India/remote")
    for r in keep:
        print(f"  {r['ats']:<16} {r['slug']:<16} {str(r['name'] or ''):<22} jobs={r['jobs']:<5} india/remote={r['india']}")


if __name__ == "__main__":
    asyncio.run(main())
