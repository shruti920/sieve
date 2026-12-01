"""Rules layer: cheap, instant, free facts about each job, plus the evidence for each.

This is the first stage of the funnel (see JOURNAL Day 2). Rules run on ALL jobs.
Whatever the rules can't decide is marked `None` ("unclear"), and only those
unclear cases will later go to the LLM.

Every fact comes with `evidence`, a short human-readable reason such as
"title contains 'Senior'". That's what lets Sieve say *why* a job was set
aside ("every no has a reason").

Everything here is a pure function (text in, facts out): no database and no
network, so it's trivial to unit-test.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

RULES_VERSION = 6  # bump when rules or the LLM merge policy change -> all jobs get re-evaluated

# ---------------------------------------------------------------- location

INDIA_PLACES = {
    # canonical city : spellings seen in the wild
    "Bengaluru": ["bengaluru", "bangalore"],
    "Gurugram": ["gurugram", "gurgaon"],
    "Delhi NCR": ["new delhi", "delhi", "ncr"],
    "Noida": ["noida"],
    "Mumbai": ["mumbai", "navi mumbai"],
    "Pune": ["pune"],
    "Hyderabad": ["hyderabad"],
    "Chennai": ["chennai"],
    "Kolkata": ["kolkata"],
    "Ahmedabad": ["ahmedabad"],
    "Jaipur": ["jaipur"],
    "Kochi": ["kochi"],
    "Chandigarh": ["chandigarh"],
    "Indore": ["indore"],
    "Coimbatore": ["coimbatore"],
    "Mysuru": ["mysuru", "mysore"],
}
INDIA_REGIONS = ["india", "karnataka", "maharashtra", "haryana", "telangana", "tamil nadu",
                 "uttar pradesh", "west bengal", "gujarat", "kerala"]

_CITY_PATTERNS = [(city, re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b", re.I))
                  for city, names in INDIA_PLACES.items()]
_INDIA_REGION = re.compile(r"\b(" + "|".join(INDIA_REGIONS) + r")\b", re.I)
_REMOTE = re.compile(r"\b(remote|distributed|anywhere|work from home|wfh)\b", re.I)
_GLOBAL = re.compile(r"\b(global|worldwide|anywhere|apac|asia)\b", re.I)
_HYBRID = re.compile(r"\bhybrid\b", re.I)
# Descriptions sometimes say where a "Remote" role may be done from.
_DESC_INDIA_OK = re.compile(
    r"\b(based|located|reside|residing|living|work(?:ing)?)\s+(in|from)\s+(india|bengaluru|bangalore)\b", re.I)


@dataclass
class Facts:
    work_mode: str = "unknown"            # onsite | hybrid | remote | unknown
    employment_type: str = "unknown"      # intern | fulltime | contract | parttime | unknown
    seniority: str = "unknown"            # intern | entry | mid | senior | lead_plus | unknown
    min_years: int | None = None          # minimum years of experience asked for
    india_cities: list[str] = field(default_factory=list)
    india_eligible: bool | None = None    # can someone in India take this job? None = unclear
    level_fit: bool | None = None         # intern/entry-level? None = unclear
    in_pool: bool | None = None           # both of the above; None = ask the LLM later
    evidence: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def parse_location(location_raw: str | None, workplace_type: str | None,
                   description: str, f: Facts) -> None:
    loc = location_raw or ""
    cities = [city for city, pat in _CITY_PATTERNS if pat.search(loc)]
    india_hit = bool(cities) or bool(_INDIA_REGION.search(loc))
    remote = bool(_REMOTE.search(loc)) or (workplace_type or "").lower() == "remote"
    f.india_cities = cities

    wt = (workplace_type or "").lower()
    if wt in ("onsite", "hybrid", "remote"):
        f.work_mode = wt
    elif _HYBRID.search(loc):
        f.work_mode = "hybrid"
    elif remote:
        f.work_mode = "remote"
    elif loc:
        f.work_mode = "onsite"

    if india_hit:
        f.india_eligible = True
        f.evidence["location"] = f"location lists India ({', '.join(cities) or 'India'})"
    elif remote and _GLOBAL.search(loc):
        f.india_eligible = True
        f.evidence["location"] = f"remote, open globally ('{loc}')"
    elif remote and _DESC_INDIA_OK.search(description):
        f.india_eligible = True
        f.evidence["location"] = "remote; description says India-based candidates are OK"
    elif remote and re.fullmatch(r"\W*(remote|distributed|anywhere)\W*", loc, re.I):
        f.india_eligible = None  # bare "Remote": from where? The LLM can read the description.
        f.evidence["location"] = f"says only '{loc}', country unclear"
    elif not loc:
        f.india_eligible = None
        f.evidence["location"] = "no location given"
    else:
        f.india_eligible = False
        f.evidence["location"] = f"location is outside India ('{loc[:80]}')"


# ---------------------------------------------------------------- level

_INTERN = re.compile(r"\b(intern|internship|co-?op|apprentice(ship)?|summer analyst)\b", re.I)
# Words that make a title clearly NOT entry-level.
_LEAD_PLUS = re.compile(
    r"\b(director|head of|vp|vice president|chief|principal|staff|distinguished|fellow|"
    r"engineering manager|senior manager|group manager|general manager|manager of|"
    r"people manager)\b"
    # "Manager, Payments" / "Head - Growth": the punctuation means a people-manager title.
    # (Plain "Product Manager" is a role name, not a seniority, so it doesn't match.)
    r"|\b(manager|head)\s*[,\-–]", re.I)
_SENIOR = re.compile(r"\b(senior|sr\.?|lead|iii|iv|v)\b|\b(engineer|developer|sde)[\s-]*(3|4|5)\b", re.I)
_MID = re.compile(r"\b(ii|intermediate|mid[\s-]?level)\b|\b(engineer|developer|sde)[\s-]*2\b", re.I)
_ENTRY = re.compile(
    r"\b(new grad(uate)?|graduate|early career|junior|jr\.?|entry[\s-]level|fresher|trainee|"
    r"university grad)\b|\b(engineer|developer|sde|analyst)[\s-]*(i|1)\b", re.I)
# "Associate" is entry-level only before an IC role: "Associate Software Engineer" yes,
# "Associate Director" / "Associate General Counsel" no.
_ASSOCIATE_ENTRY = re.compile(
    r"\bassociate\s+(software|data|backend|frontend|full[\s-]?stack|ml|machine|product|"
    r"engineer|developer|analyst|consultant|designer|qa|test)", re.I)

# "3+ years", "2-4 years", "at least 5 years", "1 to 3 yrs"... Numbers only count
# when the word "experience" is close by, so "founded 20 years ago" is ignored.
_YEARS = re.compile(
    r"(?:at least|minimum(?: of)?|min\.?)?\s*\b(\d{1,2})\s*(?:\+|plus)?\s*"
    r"(?:(?:-|–|to)\s*(\d{1,2})\s*\+?\s*)?(?:years?|yrs?)\b", re.I)


def years_required(description: str) -> tuple[int | None, str | None]:
    """Return (min years asked for, the snippet it came from).

    When a posting lists several ("5+ years backend, 2+ years Kubernetes")
    the *largest* minimum is the real bar, so we take the max of the minimums.
    """
    best: tuple[int, str] | None = None
    for m in _YEARS.finditer(description):
        lo = int(m.group(1))
        if lo > 15:  # "20 years of history" etc.
            continue
        window = description[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" not in window:
            continue
        if best is None or lo > best[0]:
            snippet = " ".join(description[max(0, m.start() - 30): m.end() + 30].split())
            best = (lo, snippet)
    return (best[0], best[1]) if best else (None, None)


def parse_level(title: str, employment_type: str | None, description: str, f: Facts) -> None:
    et = (employment_type or "").lower()
    if _INTERN.search(title) or "intern" in et:
        f.employment_type = "intern"
    elif "contract" in et or "temporary" in et:
        f.employment_type = "contract"
    elif "part" in et:
        f.employment_type = "parttime"
    elif "full" in et or "on-roll" in et or "permanent" in et:
        f.employment_type = "fulltime"

    if f.employment_type == "intern":
        f.seniority = "intern"
        f.evidence["level"] = "internship"
    elif m := _LEAD_PLUS.search(title):
        f.seniority = "lead_plus"
        f.evidence["level"] = f"title contains '{m.group(0).strip(' ,-')}'"
    elif m := _SENIOR.search(title):
        f.seniority = "senior"
        f.evidence["level"] = f"title contains '{m.group(0)}'"
    elif m := (_ENTRY.search(title) or _ASSOCIATE_ENTRY.search(title)):
        f.seniority = "entry"
        f.evidence["level"] = f"title contains '{m.group(0)}'"
    elif m := _MID.search(title):
        f.seniority = "mid"
        f.evidence["level"] = f"title contains '{m.group(0)}'"

    # Titles count too: "Product Manager | Experience : 4-8 yrs" (found by the eval, v2).
    f.min_years, snippet = years_required(f"{title}\n{description}")
    if f.min_years is not None:
        f.evidence["years"] = f"asks for {f.min_years}+ years: \"{snippet}\""

    if f.seniority in ("intern", "entry"):
        # An "entry" title that still demands 3+ years isn't really entry-level.
        f.level_fit = f.min_years is None or f.min_years <= 2
    elif f.seniority in ("mid", "senior", "lead_plus"):
        f.level_fit = False
    elif f.min_years is not None:  # title says nothing; the years decide
        f.level_fit = f.min_years <= 2
        f.evidence.setdefault("level", "title has no level word; decided by years asked")
    else:
        f.level_fit = None  # e.g. plain "Software Engineer", no years stated -> LLM
        f.evidence.setdefault("level", "no level in title and no years stated")


# ---------------------------------------------------------------- all together

def extract(title: str, location_raw: str | None, workplace_type: str | None,
            employment_type: str | None, description: str) -> Facts:
    f = Facts()
    parse_location(location_raw, workplace_type, description, f)
    parse_level(title, employment_type, description, f)
    if why := junk_reason(title, description):
        f.evidence["junk"] = why
    return set_pool(f)


# Placeholder postings seen on real boards (found in the web UI, Day 6): a job titled
# "test", a description that is only "Blah Blah Blah".
_JUNK_TITLE = re.compile(r"^\W*(test|testing|dummy|sample|do not apply|ignore)\W*(job|posting|role)?\W*$", re.I)
_JUNK_TEXT = re.compile(r"^\W*((blah|lorem ipsum|test|tbd|xxx)\W*)+$", re.I)


def junk_reason(title: str, description: str) -> str | None:
    if _JUNK_TITLE.match(title or ""):
        return f"looks like a placeholder posting (title '{title.strip()}')"
    headings = r"\b(job description|qualifications|responsibilities|additional information|company description)\b"
    body = re.sub(headings, "", description or "", flags=re.I)
    if description and _JUNK_TEXT.match(body):
        return "looks like a placeholder posting (no real description)"
    return None


def set_pool(f: Facts) -> Facts:
    """In the target pool = not a placeholder, can be done from India AND fits the level."""
    if "junk" in f.evidence:
        f.in_pool = False
        return f
    if f.india_eligible is False or f.level_fit is False:
        f.in_pool = False  # one clear "no" is enough
    elif f.india_eligible and f.level_fit:
        f.in_pool = True
    else:
        f.in_pool = None   # nothing ruled it out, something is unclear -> LLM later
    return f
