"""Tests for the LLM rerank: grounding, ordering and failures. The LLM is faked."""

from sieve import llm
from sieve import rerank as R

RESUME = "Built REST APIs in Java Spring Boot. Projects: a React dashboard."
POSTING = "Backend Developer\nBengaluru\nYou will build APIs in Java. 0-2 years of experience."


def fit(verdict, reasons=(), gaps=()):
    return R.Fit(verdict=verdict, reasons=list(reasons), gaps=list(gaps), to_check=[])


def reason(resume_quote="", job_quote=""):
    return R.Reason(point="p", resume_quote=resume_quote, job_quote=job_quote)


def test_grounding_counts_reasons_whose_quotes_are_real():
    f = fit("fit", [reason("REST APIs in Java Spring Boot", "build APIs in Java"),
                    reason("Kubernetes in production")],              # not in the resume
            [reason(job_quote="0-2 years of experience")])
    assert R.grounding(f, RESUME, POSTING) == 2 / 3


def test_a_reason_with_no_quote_at_all_is_not_grounded():
    assert R.grounding(fit("fit", [reason()]), RESUME, POSTING) == 0


def test_nothing_to_ground_is_none_not_100_percent():
    assert R.grounding(fit("not_a_fit"), RESUME, POSTING) is None


class FakeConn:
    def __init__(self, jobs):
        self.jobs = jobs

    def execute(self, sql, params):
        return [self.jobs[i] for i in params[0]]


def job(i):
    return {"id": i, "title": f"Job {i}", "description": "d", "location": "Bengaluru",
            "company": "X", "details": None}


def test_rerank_sorts_by_verdict_and_keeps_retrieval_order_for_ties(monkeypatch):
    verdicts = {1: "stretch", 2: "strong_fit", 3: "stretch", 4: "fit"}
    monkeypatch.setattr(R, "judge", lambda persona, j, d, cache: (fit(verdicts[j["id"]]), "m"))
    out = R.rerank(FakeConn({i: job(i) for i in verdicts}), {"resume": RESUME}, [1, 2, 3, 4])
    assert [j.job_id for j in out] == [2, 4, 1, 3]


def test_a_job_the_llm_could_not_judge_goes_below_the_judged_ones(monkeypatch):
    def judge(persona, j, d, cache):
        if j["id"] == 1:
            raise llm.LLMError(["down"])
        return fit("not_a_fit"), "m"

    monkeypatch.setattr(R, "judge", judge)
    out = R.rerank(FakeConn({1: job(1), 2: job(2)}), {"resume": RESUME}, [1, 2])
    assert [j.job_id for j in out] == [2, 1] and out[1].fit is None


def test_person_text_includes_dealbreakers():
    t = R.person_text({"query": "backend", "resume": "r",
                       "dealbreakers": {"levels": ["entry"], "locations": ["India"]}})
    assert "only entry roles" in t and "India" in t
