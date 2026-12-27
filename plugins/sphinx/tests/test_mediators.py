"""Tests for the two Sphinx mediators on a real scenario run."""

import pytest

from crusaders import SimulationRunner
from crusaders.scenarios import healthcare_triage
from crusaders_sphinx import (
    HumanReviewLatencyMediator,
    ReviewerAgreementMediator,
    SphinxClient,
    SphinxExpert,
)
from fake_sphinx import FakeSphinx

SCRIPT = ["approve", "amend", "reject", "approve", "amend"]


@pytest.fixture()
def report():
    with FakeSphinx(script=SCRIPT) as fake:
        runner = SimulationRunner(
            healthcare_triage.framework(),
            mediators=[HumanReviewLatencyMediator(), ReviewerAgreementMediator()],
            metrics=[],
            seed=1,
        )
        expert = SphinxExpert(client=SphinxClient(base_url=fake.base_url))
        return runner.evaluate_tasks(healthcare_triage.tasks(), expert=expert)


def test_both_mediators_present(report):
    keys = set(report.aggregated())
    assert {"human_review_latency", "reviewer_agreement"}.issubset(keys)


def test_reviewer_agreement_values(report):
    # ed-001 keeps the low-risk plan step on the AI, so it has one reviewed step;
    # ed-002 and ed-003 keep both expert steps.
    expected = [
        {"agreed": 1, "amended": 0, "rejected": 0, "n": 1},
        {"agreed": 0, "amended": 1, "rejected": 1, "n": 2},
        {"agreed": 1, "amended": 1, "rejected": 0, "n": 2},
    ]
    values = [1.0, 0.0, 0.5]
    for run, detail, value in zip(report.runs, expected, values):
        result = run.mediators["reviewer_agreement"]
        assert result.detail == detail
        assert result.value == pytest.approx(value)
        assert len(result.series) == detail["n"]
        assert result.higher_is_better is True


def test_human_review_latency_values(report):
    for run, n_reviews in zip(report.runs, [1, 2, 2]):
        result = run.mediators["human_review_latency"]
        assert result.detail["n_reviews"] == n_reviews
        assert len(result.series) == n_reviews
        assert result.detail["p50"] == pytest.approx(result.value)
        assert result.detail["p95"] == result.detail["max"]
        assert result.detail["max"] >= result.detail["p50"]
        assert result.higher_is_better is False


def test_only_sphinx_steps_are_counted(report):
    assert [
        run.mediators["reviewer_agreement"].detail["n"] for run in report.runs
    ] == [1, 2, 2]
