"""Plugin entry point for ``crusaders-sphinx``."""

from __future__ import annotations

from crusaders import PluginSpec

from .expert import SphinxExpert
from .mediators import HumanReviewLatencyMediator, ReviewerAgreementMediator
from .observer import SphinxObserver

__all__ = ["plugin_spec"]


def plugin_spec() -> PluginSpec:
    """Return the plugin declaration consumed by ``load_plugins``."""
    return PluginSpec(
        name="sphinx",
        version="0.1.0",
        description="SphinxGo approval queues as experts plus capture-chain auditing.",
        provides={
            "actor.expert": {"sphinx": SphinxExpert},
            "observer": {"sphinx": SphinxObserver},
            "mediator": {
                "human_review_latency": HumanReviewLatencyMediator,
                "reviewer_agreement": ReviewerAgreementMediator,
            },
        },
    )
