from sieve.sections import job_card, useful_text

POSTING = """Company Description
Swiggy is India's leading on-demand delivery platform.
We operate in 500 cities.

About the role
You will build backend services for payments.

Key Responsibilities
- Design APIs in Go and Python
- Own services end to end

Qualifications
- 0-2 years of experience
- Strong DSA fundamentals

What we offer
- Free meals
- Health insurance

Equal Opportunity Employer
We do not discriminate."""


def test_keeps_role_and_requirements_drops_boilerplate():
    t = useful_text(POSTING)
    assert "backend services for payments" in t
    assert "Design APIs in Go" in t
    assert "0-2 years" in t
    assert "500 cities" not in t       # company description dropped
    assert "Free meals" not in t       # benefits dropped
    assert "discriminate" not in t     # legal text dropped


def test_no_headings_falls_back_to_full_text():
    plain = "We need a React developer.\nYou should know TypeScript."
    assert useful_text(plain) == plain


def test_card_has_header_and_respects_limit():
    card = job_card("SDE Intern", "Swiggy", "Engineering", "Bengaluru", POSTING, max_chars=60)
    first, rest = card.split("\n", 1)
    assert first == "SDE Intern at Swiggy (Engineering). Location: Bengaluru."
    assert len(rest) <= 60
