"""Fetch jobs from public ATS job-board APIs and normalise them to one shape.

Every company uses some Applicant Tracking System (ATS). Greenhouse, Lever and
Ashby publish each customer's open jobs as public JSON, which is meant to be
read (companies embed it in their careers pages). So we don't scrape HTML or
touch sites like LinkedIn that forbid automated access.

Each ATS returns a different shape. The adapters below map all three into one
`NormalizedJob`, so nothing downstream needs to know which ATS a job came from.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from pydantic import BaseModel

from ..text import content_hash, html_to_text, normalize_whitespace


class NormalizedJob(BaseModel):
    external_id: str
    title: str
    url: str | None
    location_raw: str | None
    department: str | None
    employment_type: str | None
    workplace_type: str | None
    description: str
    raw: dict[str, Any]

    @property
    def hash(self) -> str:
        return content_hash(self.title, self.location_raw, self.employment_type,
                            self.workplace_type, self.description)


class BoardFetchError(Exception):
    """The board could not be read. Callers must NOT treat this as 'zero jobs'."""


URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings",
}
ATS_NAMES = tuple(URLS)


async def _get_json(client: httpx.AsyncClient, url: str, **params) -> Any:
    try:
        r = await client.get(url, params=params or None)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise BoardFetchError(f"{type(e).__name__}: {e}") from e


async def fetch_board(client: httpx.AsyncClient, ats: str, slug: str) -> list[NormalizedJob]:
    if ats == "smartrecruiters":
        return await _fetch_smartrecruiters(client, slug)
    data = await _get_json(client, URLS[ats].format(slug=slug))
    if ats == "greenhouse":
        return [_greenhouse(j) for j in data["jobs"]]
    if ats == "lever":
        return [_lever(j) for j in data]
    return [_ashby(j) for j in data["jobs"] if j.get("isListed", True)]


async def _fetch_smartrecruiters(client: httpx.AsyncClient, slug: str) -> list[NormalizedJob]:
    """SmartRecruiters is different in two ways:
    1. The list is paginated (max 100 per page), so we loop over pages.
    2. The list has no description, so we fetch each posting's detail page.
       That's one extra request per job. It's fine for a few hundred, and it's
       why discovery only keeps SmartRecruiters boards that are mostly Indian.
    """
    url = URLS["smartrecruiters"].format(slug=slug)
    postings, offset = [], 0
    while True:
        page = await _get_json(client, url, limit=100, offset=offset)
        postings += page["content"]
        offset += 100
        if offset >= page["totalFound"] or not page["content"]:
            break
    sem = asyncio.Semaphore(4)

    async def detail(p: dict) -> NormalizedJob:
        async with sem:
            return _smartrecruiters(await _get_json(client, p["ref"]))

    # If any single detail call fails, the whole board fails, so we never
    # store a half-read board (which would wrongly "close" the missing jobs).
    return list(await asyncio.gather(*(detail(p) for p in postings)))


def _greenhouse(j: dict) -> NormalizedJob:
    depts = ", ".join(d["name"] for d in j.get("departments") or [])
    return NormalizedJob(
        external_id=str(j["id"]),
        title=j["title"].strip(),
        url=j.get("absolute_url"),
        location_raw=(j.get("location") or {}).get("name"),
        department=depts or None,
        employment_type=None,  # Greenhouse doesn't expose it consistently; the LLM step will infer it
        workplace_type=None,
        description=html_to_text(j.get("content")),
        raw=j,
    )


def _lever(j: dict) -> NormalizedJob:
    cats = j.get("categories") or {}
    locs = cats.get("allLocations") or [cats.get("location")]
    # Lever splits the posting: intro text + titled lists (Responsibilities,
    # Requirements...) + closing text. Requirements matter most for matching,
    # so we stitch every part back together.
    parts = [j.get("descriptionPlain") or ""]
    for lst in j.get("lists") or []:
        parts.append(f"{lst.get('text', '')}\n{html_to_text(lst.get('content'))}")
    parts.append(j.get("additionalPlain") or "")
    return NormalizedJob(
        external_id=j["id"],
        title=j["text"].strip(),
        url=j.get("hostedUrl"),
        location_raw=" / ".join(l for l in locs if l) or None,
        department=cats.get("department") or cats.get("team"),
        employment_type=cats.get("commitment"),
        workplace_type=j.get("workplaceType"),
        description=normalize_whitespace("\n\n".join(p for p in parts if p)),
        raw=j,
    )


def _smartrecruiters(j: dict) -> NormalizedJob:
    loc = j.get("location") or {}
    sections = (j.get("jobAd") or {}).get("sections") or {}
    parts = []
    for key in ("jobDescription", "qualifications", "additionalInformation", "companyDescription"):
        s = sections.get(key) or {}
        if s.get("text"):
            parts.append(f"{s.get('title', '')}\n{html_to_text(s['text'])}")
    workplace = "remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else None
    location = loc.get("fullLocation") or ", ".join(
        x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x)
    return NormalizedJob(
        external_id=str(j["id"]),
        title=j["name"].strip(),
        url=j.get("postingUrl"),
        location_raw=location or None,
        department=(j.get("department") or {}).get("label") or (j.get("function") or {}).get("label"),
        employment_type=(j.get("typeOfEmployment") or {}).get("label"),
        workplace_type=workplace,
        description=normalize_whitespace("\n\n".join(parts)),
        raw=j,
    )


def _ashby(j: dict) -> NormalizedJob:
    locs = [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []]
    workplace = j.get("workplaceType") or ("Remote" if j.get("isRemote") else None)
    return NormalizedJob(
        external_id=j["id"],
        title=j["title"].strip(),
        url=j.get("jobUrl"),
        location_raw=" / ".join(l for l in locs if l) or None,
        department=j.get("department") or j.get("team"),
        employment_type=j.get("employmentType"),
        workplace_type=workplace,
        description=normalize_whitespace(j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml"))),
        raw=j,
    )
