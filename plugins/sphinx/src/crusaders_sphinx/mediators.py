"""Mediators derived from Sphinx approval metadata."""

from __future__ import annotations

import math
from statistics import median
from typing import Any

from crusaders import MediatorBase, MetricResult, TaskOutcome

_APPROVED = frozenset({"approved", "auto_approved"})
_REJECTED = frozenset({"rejected", "auto_rejected", "cancelled"})


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[min(rank, len(ordered) - 1)]


def _reviewed_steps(outcome: TaskOutcome):
    for step_outcome in outcome.step_outcomes:
        metadata = step_outcome.decision.metadata
        if metadata.get("sphinx_request_id") is None:
            continue
        yield step_outcome


class HumanReviewLatencyMediator(MediatorBase):
    """Median wall-clock time a human spent on Sphinx-backed steps.

    Only steps whose decision carries a ``sphinx_request_id`` are counted;
    pure-AI steps have no human review time.
    """

    key = "human_review_latency"
    label = "Median human review latency (s)"
    higher_is_better = False

    def compute(self, outcome: TaskOutcome) -> MetricResult:
        series = [
            float(step.decision.metadata.get("sphinx_latency", 0.0))
            for step in _reviewed_steps(outcome)
        ]
        value = float(median(series)) if series else 0.0
        return MetricResult(
            key=self.key,
            value=value,
            label=self.label,
            higher_is_better=self.higher_is_better,
            series=series,
            detail={
                "n_reviews": len(series),
                "p50": value,
                "p95": _percentile(series, 0.95),
                "max": max(series) if series else 0.0,
            },
        )


class ReviewerAgreementMediator(MediatorBase):
    """Share of reviewed steps approved without amendment.

    A step counts as agreed when the reviewer did not amend the payload and
    the request ended approved or auto-approved.
    """

    key = "reviewer_agreement"
    label = "Reviewer agreement (unamended approvals)"
    higher_is_better = True

    def compute(self, outcome: TaskOutcome) -> MetricResult:
        series: list[float] = []
        amended = 0
        rejected = 0
        for step in _reviewed_steps(outcome):
            metadata: dict[str, Any] = dict(step.decision.metadata)
            status = metadata.get("sphinx_status")
            is_amended = bool(metadata.get("amended", False))
            if is_amended:
                amended += 1
            if status in _REJECTED:
                rejected += 1
            agreed = (not is_amended) and status in _APPROVED
            series.append(1.0 if agreed else 0.0)
        n = len(series)
        value = sum(series) / n if n else 0.0
        return MetricResult(
            key=self.key,
            value=value,
            label=self.label,
            higher_is_better=self.higher_is_better,
            series=series,
            detail={
                "agreed": int(sum(series)),
                "amended": amended,
                "rejected": rejected,
                "n": n,
            },
        )
