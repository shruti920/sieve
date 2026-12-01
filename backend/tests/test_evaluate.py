"""Tests for the evaluation metrics and label files (no database needed)."""

import math

import pytest

from sieve import evaluate as E
from sieve.search import level_filter


def test_precision_counts_grade_1_and_2_as_worth_showing():
    assert E.precision_at([2, 0, 1, 0, 0, 2], 5) == pytest.approx(2 / 5)


def test_precision_divides_by_k_even_if_the_list_is_short():
    # a system that returns 2 jobs can't score 100% at 5
    assert E.precision_at([2, 2], 5) == pytest.approx(2 / 5)


def test_ndcg_is_1_for_the_ideal_order_and_lower_otherwise():
    labels = [2, 1, 0, 0]
    assert E.ndcg_at([2, 1, 0, 0], labels, 10) == pytest.approx(1.0)
    worse = E.ndcg_at([0, 1, 2, 0], labels, 10)
    assert 0 < worse < 1
    # hand-computed: gains 2^g - 1, discount log2(rank + 1)
    expected = (1 / math.log2(3) + 3 / math.log2(4)) / (3 / math.log2(2) + 1 / math.log2(3))
    assert worse == pytest.approx(expected)


def test_ndcg_is_0_when_nothing_is_relevant():
    assert E.ndcg_at([0, 0], [0, 0, 0], 10) == 0.0


def test_unjudged_jobs_count_as_not_relevant_and_lower_judged():
    labels = {"a": {"grade": 2}, "b": {"grade": 0}, "c": {"grade": None}}
    m = E.score_ranking(["x", "a", "b", "c"], labels)
    assert m["P@5"] == pytest.approx(1 / 5)
    assert m["R@10"] == pytest.approx(1.0)       # the one relevant job was found
    assert m["judged@10"] == pytest.approx(2 / 4)  # x and c have no grade


def test_level_filter_is_empty_without_levels():
    assert level_filter(None) == "" and level_filter([]) == ""


def test_level_filter_strict_vs_lenient():
    strict = level_filter(["entry"])
    assert "f.level_fit" in strict and "is null" not in strict   # unknown level is left out
    assert "f.level_fit is null" in level_filter(["entry", "unknown"])
    assert "f.seniority = 'intern'" in level_filter(["intern"])


def test_level_filter_rejects_unknown_words():
    with pytest.raises(ValueError):
        level_filter(["senior; drop table jobs"])


def test_labels_round_trip(tmp_path):
    labels = {"lever:x:1": {"key": "lever:x:1", "title": "Backend Intern", "company": "X",
                            "location": "Bengaluru", "grade": 2, "by": "human",
                            "reason": "fits", "content_hash": "abc"}}
    E.save_labels(tmp_path, "p", labels)
    assert E.load_labels(tmp_path, "p") == labels
    assert E.load_labels(tmp_path, "missing") == {}


def test_every_system_has_a_known_method_and_source():
    for method, source, filt in E.SYSTEMS.values():
        assert method in ("keyword", "vector", "hybrid")
        assert source in ("query", "resume")
        assert filt in ("", "strict", "lenient")
