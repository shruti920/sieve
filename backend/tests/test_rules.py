"""Unit tests for the rules layer. Every case here came from a real title or
location string seen in the ingested data."""

import pytest

from sieve.rules import extract, years_required


def facts(title="Software Engineer", loc="Bengaluru, India", wt=None, et=None, desc=""):
    return extract(title, loc, wt, et, desc)


@pytest.mark.parametrize("loc, wt, desc, expected", [
    ("Bengaluru, India", None, "", True),
    ("Bangalore - DD", None, "", True),
    ("Noida, Uttar Pradesh / Bangalore, Karnataka", None, "", True),
    ("Remote - India", None, "", True),
    ("Remote, Global", None, "", True),
    ("Remote - USA", None, "", False),
    ("San Francisco, CA, New York, NY, Portland, OR, or Remote within Canada or United States", None, "", False),
    ("Indianapolis, IN", None, "", False),             # the bug from Day 1
    ("Remote", "Remote", "", None),                     # remote from where? unclear
    ("Remote", "Remote", "You can be based in India.", True),
    ("Distributed", None, "", None),
    (None, None, "", None),
    ("London; Bengaluru", "Hybrid", "", True),          # one Indian office is enough
])
def test_india_eligibility(loc, wt, desc, expected):
    assert facts(loc=loc, wt=wt, desc=desc).india_eligible is expected


@pytest.mark.parametrize("title, et, seniority", [
    ("Backend Engineering Intern", None, "intern"),
    ("Talent Acquisition Internship", None, "intern"),
    ("Software Engineer", "Intern", "intern"),
    ("Senior Software Engineer", None, "senior"),
    ("Sr. Data Scientist", None, "senior"),
    ("Staff Machine Learning Engineer, Homefeed", None, "lead_plus"),
    ("Engineering Manager, Payments", None, "lead_plus"),
    ("Manager, Internal Audit", None, "lead_plus"),
    ("Associate Director, Finance", None, "lead_plus"),
    ("Product Manager", None, "unknown"),               # role name, not a level
    ("Software Engineer I", None, "entry"),
    ("SDE-1", None, "entry"),
    ("SDE 2", None, "mid"),
    ("Software Engineer, New Grad", None, "entry"),
    ("Associate Software Engineer", None, "entry"),
    ("Software Engineer II", None, "mid"),
    ("Intermediate Backend Engineer, India", None, "mid"),     # found by the eval (v2)
    ("Software Engineer, Infrastructure", None, "unknown"),
])
def test_seniority(title, et, seniority):
    assert facts(title=title, et=et).seniority == seniority


def test_years_need_the_word_experience_nearby():
    assert years_required("Founded 12 years ago, we build payments.")[0] is None
    assert years_required("You have 3+ years of experience with Python.")[0] == 3
    assert years_required("0-2 years of relevant experience")[0] == 0


def test_years_takes_the_highest_minimum():
    d = "5+ years of backend experience. 2+ years of experience with Kubernetes."
    assert years_required(d)[0] == 5


def test_entry_title_demanding_many_years_is_not_entry():
    f = facts(title="Associate Software Engineer", desc="Requires 4+ years of experience.")
    assert f.level_fit is False


def test_plain_title_decided_by_years():
    assert facts(desc="1+ years of experience in React").level_fit is True
    assert facts(desc="6+ years of experience in React").level_fit is False
    assert facts(desc="").level_fit is None              # left for the LLM


def test_years_in_the_title_count():
    # found by the eval (v2): these were in a fresher's pool
    f = facts(title="Product Management - UPI Product | Experience : 6-9 yrs", desc="Own the UPI charter.")
    assert (f.min_years, f.level_fit) == (6, False)


def test_connection_errors_never_show_the_password():
    from sieve.db import redact
    url = "postgresql://postgres.abc:[fake-word-123456]@pooler.example.com:5432/postgres"
    msg = "failed to resolve host '123456]@pooler.example.com': getaddrinfo failed"
    out = redact(msg, url)
    assert "3456" not in out and "pooler.example.com" in out


def test_pool_logic_and_evidence():
    f = facts(title="Backend Engineering Intern", loc="Bengaluru")
    assert f.in_pool is True and "Bengaluru" in f.evidence["location"]
    f = facts(title="Senior Software Engineer", loc="Remote")
    assert f.in_pool is False                            # one clear 'no' beats an unclear
    assert "Senior" in f.evidence["level"]
    assert facts(loc="Remote", desc="").in_pool is None


@pytest.mark.parametrize("title, desc, junk", [
    ("test", "Some text about the role.", True),          # Whatfix, seen in the web UI
    ("Software Engineer, Backend",                         # Unacademy, the real text
     "Job Description\nBlah Blah Blah\n\nQualifications\nBlah Blah Blah\n\n"
     "Additional Information\nBlah Blah Blah\n\nCompany Description\nBlah Blah Blah", True),
    ("Test Engineer", "Write test plans for our app.", False),  # a real job with "test" in it
    ("Software Engineer", "We test everything. Build APIs.", False),
])
def test_placeholder_postings_are_set_aside(title, desc, junk):
    f = facts(title=title, desc=desc)
    assert ("junk" in f.evidence) is junk
    if junk:
        assert f.in_pool is False
