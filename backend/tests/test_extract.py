"""Tests for Stage 2b: quote checking and merging LLM answers into the rules' facts."""

from sieve.extract import JobRead, merge, quote_found, verify
from sieve.rules import extract


def read(**kw):
    base = dict(level="unclear", level_quote="", min_years=None, india="unclear", india_quote="",
                grad_years=[], degree="", eligibility_quote="", duration_months=None, start="",
                dates_quote="")
    return JobRead(**{**base, **kw})


def test_quote_must_really_be_in_the_text():
    text = "We welcome  fresh graduates.\nYou’ll work on payments."
    assert quote_found("we welcome fresh graduates", text)       # case and spacing don't matter
    assert quote_found("You'll work on payments", text)          # curly vs straight quote
    assert quote_found("We welcome ... payments", text)          # elision, pieces in order
    assert not quote_found("payments ... fresh graduates", text)  # wrong order
    assert not quote_found("open to freshers", text)              # paraphrase
    assert not quote_found("", text)


def test_stitched_location_list_is_rejected():
    # seen on a real job: the model joined two parts of a long location list
    loc = "Australia - Remote / India - Remote / Singapore / Mumbai, India"
    assert not quote_found("India - Remote / Mumbai, India", loc)


def test_verify_checks_each_fact_separately():
    job = {"title": "Software Engineer", "company": "X", "location_raw": "Remote", "employment_type": None,
           "description": "Open to new graduates. Must be based in India."}
    v = verify(read(level="entry", level_quote="Open to new graduates",
                    india="yes", india_quote="based anywhere in India"), job)
    assert v["level"] is True and v["india"] is False


def test_verified_answer_fills_in_an_unclear_level():
    f = extract("Software Engineer", "Bengaluru", None, None, "Build APIs.")
    assert f.level_fit is None and f.in_pool is None
    r = read(level="entry", level_quote="open to new graduates")
    assert merge(f, r.model_dump(), {"level": True})
    assert (f.seniority, f.level_fit, f.in_pool) == ("entry", True, True)
    assert "open to new graduates" in f.evidence["level"]


def test_unverified_answer_changes_nothing():
    f = extract("Software Engineer", "Bengaluru", None, None, "Build APIs.")
    r = read(level="senior", level_quote="made up words")
    assert not merge(f, r.model_dump(), {"level": False})
    assert f.level_fit is None and "isn't in the posting" in f.evidence["level"]


def test_llm_never_overrides_a_rules_decision():
    f = extract("Senior Software Engineer", "Bengaluru", None, None, "")
    r = read(level="entry", level_quote="Senior Software Engineer")
    merge(f, r.model_dump(), {"level": True})
    assert f.seniority == "senior" and f.level_fit is False


def test_entry_level_that_asks_for_many_years_does_not_fit():
    f = extract("Software Engineer", "Bengaluru", None, None, "Build APIs.")
    merge(f, read(level="entry", level_quote="x", min_years=4).model_dump(), {"level": True})
    assert f.level_fit is False and f.in_pool is False


def test_location_answer_fills_bare_remote():
    f = extract("Backend Engineering Intern", "Remote", "Remote", None, "")
    assert f.india_eligible is None
    merge(f, read(india="no", india_quote="US only").model_dump(), {"india": True})
    assert f.india_eligible is False and f.in_pool is False


def test_quotes_from_the_header_lines_the_model_was_shown_count():
    # found on Day 4: "Employment type: Intern" was rejected though the model was shown it
    job = {"title": "Social Media Intern", "company": "X", "location_raw": "Noida, Uttar Pradesh",
           "employment_type": "Intern", "description": "Run our Instagram."}
    v = verify(read(level="intern", level_quote="Employment type: Intern",
                    india="yes", india_quote="Location: Noida, Uttar Pradesh"), job)
    assert v["level"] and v["india"]


def test_known_years_decide_like_the_rules_do():
    # found on Day 4: "2-5 years" was set aside because the model called it "mid"
    f = extract("Graphic Designer", "Bengaluru", None, None, "Make ads.")
    merge(f, read(level="mid", level_quote="x", min_years=2).model_dump(), {"level": True})
    assert f.level_fit is True and f.in_pool is True


def test_absurd_years_are_ignored_but_senior_still_does_not_fit():
    f = extract("Growth Affiliates", "Noida", None, None, "Grow.")
    merge(f, read(level="senior", level_quote="x", min_years=810).model_dump(), {"level": True})
    assert f.min_years is None and f.level_fit is False
