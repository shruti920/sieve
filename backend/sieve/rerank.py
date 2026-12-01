"""Stage 4: an LLM judges each top job against one person's resume.

Retrieval (search.py) finds ~20 plausible jobs fast and free. It can't tell that
"React" in a resume and "React Native" in a posting are different work, or that
an ML internship asking for published papers is a stretch for a second-year
student. The rerank reads both texts and answers, per job:

  verdict    strong_fit | fit | stretch | not_a_fit
  reasons    why it fits, each tied to the resume and the posting by exact quotes
  gaps       what the job asks for that the resume doesn't show
  to_check   what the posting doesn't say but matters (dates, eligibility...)

"Pointwise" (one job per call) on purpose: each answer is cached by (resume,
job text), so a new job costs one call and an unchanged one costs nothing, and a
long list never pushes the person's resume out of the model's attention.

Every quote is checked (extract.quote_found). The share of reasons whose quotes
check out is the *grounding rate*, reported by the eval: a cheap, exact test
for "did the model make things up", no second LLM needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from . import llm
from .extract import quote_found
from .sections import useful_text

PROMPT_VERSION = 1
DEPTH = 20                       # how many retrieved jobs get judged
SCORE = {"strong_fit": 3, "fit": 2, "stretch": 1, "not_a_fit": 0}


class Reason(BaseModel):
    point: str = Field(description="one short plain sentence")
    resume_quote: str = Field(description="exact words from the resume this rests on, or ''")
    job_quote: str = Field(description="exact words from the posting this rests on, or ''")


class Fit(BaseModel):
    verdict: Literal["strong_fit", "fit", "stretch", "not_a_fit"]
    reasons: list[Reason] = Field(description="1 to 3 reasons it fits (empty if not_a_fit)")
    gaps: list[Reason] = Field(description="0 to 3 things the job needs that the resume doesn't show")
    to_check: list[str] = Field(description="0 to 3 things the posting leaves unclear that matter "
                                            "for this person, e.g. internship dates or eligible batch")


SYSTEM = """You help students and new graduates in India decide which jobs to apply to.
You get one person (what they want, their dealbreakers, their resume) and one job posting.
Judge how well the job fits the person.

verdict:
- strong_fit: they meet the core requirements and it is the kind of work they want. Apply.
- fit: worth applying; small gaps only.
- stretch: possible, but a real gap in skills, field or experience level, or it is only
  next to what they want.
- not_a_fit: breaks a dealbreaker, needs much more experience, or is unrelated to what
  they want or can do.

Experience: in this app "entry-level" means open to freshers OR asking for at most 2 years.
Many such postings hire freshers. For a student or new graduate, a role asking for 1 to 2
years is a gap to mention (fit or stretch, depending on the rest), not by itself not_a_fit.
3 or more years required is not_a_fit for them.

Rules:
- Write every point to the person, as "you". Keep points about the work and skills:
  location and level were already filtered, don't list them as reasons.
- Judge substance, not shared keywords: "React" is not "React Native", "data entry" is not
  data science.
- Every reason and gap must rest on words you copy exactly (max 20 words) from the resume
  and/or the posting. Never claim a skill the resume doesn't show.
- Judge only skills, experience, interests and the posting's stated requirements. The
  person's college, name, gender or background must not change the verdict.
- If the posting restricts eligibility (graduation year, degree, dates) and the resume
  shows the person fails it, the verdict is not_a_fit. If it can't be told, add it to to_check."""


def person_text(persona: dict) -> str:
    deal = persona.get("dealbreakers") or {}
    parts = [f"Wants: {persona['query']}"]
    if deal.get("levels"):
        parts.append(f"Level dealbreaker: only {', '.join(deal['levels'])} roles")
    if deal.get("locations"):
        parts.append(f"Location dealbreaker: {', '.join(deal['locations'])}")
    parts.append(f"Resume:\n{persona['resume'].strip()}")
    return "\n".join(parts)


def job_text(job: dict, details: dict | None = None) -> str:
    head = f"{job['title']} at {job['company']}. Location: {job.get('location') or 'not given'}."
    if details:
        facts = []
        if details.get("grad_years"):
            facts.append(f"graduation years accepted: {details['grad_years']}")
        if details.get("degree"):
            facts.append(f"degree required: {details['degree']}")
        if details.get("duration_months"):
            facts.append(f"internship length: {details['duration_months']} months")
        if details.get("start"):
            facts.append(f"start: {details['start']}")
        if facts:
            head += "\nRead from the posting: " + "; ".join(facts) + "."
    return f"{head}\n{useful_text(job['description'] or '', max_chars=3500)}"


@dataclass
class Judged:
    job_id: int
    base_rank: int               # position in the retrieval list, from 1
    fit: Fit | None              # None if every LLM failed for this job
    model: str = ""
    grounded: float | None = None  # share of reasons/gaps whose quotes check out

    @property
    def score(self) -> int:
        return SCORE[self.fit.verdict] if self.fit else -1


def grounding(fit: Fit, resume: str, posting: str) -> float | None:
    """Share of reasons and gaps that rest on at least one quote, all of which are real."""
    items = fit.reasons + fit.gaps
    if not items:
        return None
    ok = 0
    for r in items:
        quotes = [(r.resume_quote, resume), (r.job_quote, posting)]
        given = [(q, text) for q, text in quotes if q.strip()]
        ok += bool(given) and all(quote_found(q, text) for q, text in given)
    return ok / len(items)


def judge(persona: dict, job: dict, details: dict | None, cache=None) -> tuple[Fit, str]:
    user = f"## Person\n{person_text(persona)}\n\n## Job\n{job_text(job, details)}"
    ans = llm.ask("rerank", SYSTEM, user, Fit, cache=cache)
    return ans.value, ans.model


def rerank(conn, persona: dict, job_ids: list[int], cache=None, log=None) -> list[Judged]:
    """Judge each job and sort: best verdict first, retrieval order breaks ties.
    A job the LLM couldn't judge keeps its place below the judged ones."""
    jobs = {r["id"]: r for r in conn.execute(
        """select j.id, j.title, j.description, j.location_raw as location,
                  coalesce(c.name, initcap(c.slug)) as company, d.data as details
           from jobs j join companies c on c.id = j.company_id
           left join job_details d on d.job_id = j.id and d.content_hash = j.content_hash
           where j.id = any(%s)""", (job_ids,))}
    out = []
    for rank, jid in enumerate(job_ids, start=1):
        job = jobs[jid]
        try:
            fit, model = judge(persona, job, job["details"], cache)
        except llm.LLMError as e:
            if log:
                log(f"  could not judge job {jid}: {e}")
            out.append(Judged(jid, rank, None))
            continue
        posting = f"{job['title']}\n{job['location'] or ''}\n{job['description'] or ''}"
        out.append(Judged(jid, rank, fit, model, grounding(fit, persona["resume"], posting)))
    out.sort(key=lambda j: (-j.score, j.base_rank))
    return out
