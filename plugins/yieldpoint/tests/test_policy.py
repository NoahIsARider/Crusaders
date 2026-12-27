"""Tests for DeclarativeHandoverPolicy."""

from pathlib import Path

import pytest

from crusaders import (
    AutonomyLevel,
    HandoverTrigger,
    OrganizationalMetaknowledge,
    Role,
    SessionState,
    StepContext,
    StepSpec,
    TaskSpec,
)
from crusaders_yieldpoint import (
    DeclarativeHandoverPolicy,
    PolicySchemaError,
    apply_moderators,
    load_policy,
    plugin_spec,
)

BASE = {
    "initialLevel": "consultant",
    "rules": [
        {
            "id": "risk-gate",
            "from": "any",
            "when": [{"type": "risk", "above": 0.6}],
            "to": "operator",
            "priority": 10,
        },
        {
            "id": "confidence-drop",
            "from": ["approver", "observer", "machine-only"],
            "when": [{"type": "confidence", "below": 0.4}],
            "to": "consultant",
        },
    ],
}


def policy(document=None) -> DeclarativeHandoverPolicy:
    return DeclarativeHandoverPolicy(document or BASE)


def context(
    *,
    risk: float = 0.2,
    ai_confidence: float = 0.9,
    state=None,
    requires_expert: bool = False,
    controller: Role = Role.AI,
) -> StepContext:
    task = TaskSpec("t1", "task")
    spec = StepSpec("s1", "step", complexity=0.5, risk=risk, requires_expert=requires_expert)
    return StepContext(
        task,
        spec,
        0,
        state=dict(state or {}),
        current_controller=controller,
        ai_confidence=ai_confidence,
    )


def test_requires_expert_short_circuits():
    decision = policy().decide(context(requires_expert=True, risk=0.1), SessionState())
    assert decision.hand_over is True
    assert decision.direction is Role.EXPERT
    assert decision.reason == "step requires expert"


def test_risk_rule_moves_to_operator_level():
    session = SessionState()
    decision = policy().decide(context(risk=0.8), session)
    assert decision.hand_over is True
    assert decision.direction is Role.EXPERT
    assert decision.trigger is HandoverTrigger.POLICY
    assert "risk-gate" in decision.reason
    assert session.autonomy_level is AutonomyLevel.OPERATOR


def test_no_rule_matched():
    decision = policy().decide(context(risk=0.2, ai_confidence=0.9), SessionState())
    assert decision.hand_over is False
    assert decision.direction is None
    assert decision.reason == "no rule matched"


def test_confidence_drop_from_observer():
    session = SessionState()
    decision = policy().decide(context(risk=0.2, ai_confidence=0.2), session)
    assert decision.direction is Role.EXPERT
    assert "confidence-drop" in decision.reason
    assert session.autonomy_level is AutonomyLevel.CONSULTANT


def test_from_filter_blocks_rule():
    document = {
        "initialLevel": "observer",
        "rules": [
            {
                "id": "only-observer",
                "from": ["observer"],
                "when": [{"type": "confidence", "below": 0.5}],
                "to": "consultant",
            }
        ],
    }
    session = SessionState(autonomy_level=AutonomyLevel.APPROVER)
    decision = policy(document).decide(context(ai_confidence=0.2), session)
    assert decision.hand_over is False
    assert session.autonomy_level is AutonomyLevel.APPROVER


def test_priority_wins_over_declaration_order():
    document = {
        "initialLevel": "consultant",
        "rules": [
            {
                "id": "low",
                "when": [{"type": "confidence", "below": 0.5}],
                "to": "consultant",
            },
            {
                "id": "high",
                "when": [{"type": "risk", "above": 0.5}],
                "to": "operator",
                "priority": 9,
            },
        ],
    }
    session = SessionState()
    decision = policy(document).decide(context(risk=0.8, ai_confidence=0.2), session)
    assert "high" in decision.reason
    assert session.autonomy_level is AutonomyLevel.OPERATOR


def test_equal_priority_uses_declaration_order():
    document = {
        "initialLevel": "consultant",
        "rules": [
            {
                "id": "first",
                "when": [{"type": "confidence", "below": 0.5}],
                "to": "collaborator",
            },
            {
                "id": "second",
                "when": [{"type": "risk", "above": 0.5}],
                "to": "operator",
            },
        ],
    }
    session = SessionState()
    decision = policy(document).decide(context(risk=0.8, ai_confidence=0.2), session)
    assert "first" in decision.reason
    assert session.autonomy_level is AutonomyLevel.COLLABORATOR


def test_timeout_uses_simulated_seconds():
    document = {
        "initialLevel": "observer",
        "rules": [
            {
                "id": "timeout-escalate",
                "when": [{"type": "timeout", "afterMs": 500}],
                "to": "approver",
            }
        ],
    }
    session = SessionState(autonomy_level=AutonomyLevel.OBSERVER, ai_active_seconds=0.6)
    decision = policy(document).decide(context(), session)
    assert decision.hand_over is True
    assert decision.direction is Role.AI
    assert session.autonomy_level is AutonomyLevel.APPROVER


def test_human_request_signal():
    document = {
        "initialLevel": "observer",
        "rules": [{"id": "human", "when": [{"type": "human-request"}], "to": "collaborator"}],
    }
    session = SessionState()
    decision = policy(document).decide(context(state={"human_request": True}), session)
    assert decision.direction is Role.EXPERT
    assert session.autonomy_level is AutonomyLevel.COLLABORATOR


def test_extra_signals_are_merged():
    document = {
        "initialLevel": "observer",
        "rules": [
            {
                "id": "queue",
                "when": [{"type": "signal", "name": "queue_depth", "above": 4}],
                "to": "approver",
            }
        ],
    }
    session = SessionState()
    decision = policy(document).decide(
        context(state={"signals": {"queue_depth": 5, "ignored": "text"}}), session
    )
    assert decision.hand_over is True
    assert session.autonomy_level is AutonomyLevel.APPROVER


def test_missing_signal_does_not_match():
    document = {
        "initialLevel": "observer",
        "rules": [
            {
                "id": "queue",
                "when": [{"type": "signal", "name": "queue_depth", "above": 4}],
                "to": "approver",
            }
        ],
    }
    decision = policy(document).decide(context(), SessionState())
    assert decision.hand_over is False


def test_cost_is_fatigue():
    document = {
        "initialLevel": "observer",
        "rules": [{"id": "cost", "when": [{"type": "cost", "above": 0.8}], "to": "machine-only"}],
    }
    session = SessionState(autonomy_level=AutonomyLevel.OBSERVER, fatigue=0.9)
    decision = policy(document).decide(context(), session)
    assert decision.hand_over is True
    assert session.autonomy_level is AutonomyLevel.MACHINE_ONLY


def test_level_change_without_role_change_is_recorded_in_reason():
    document = {
        "initialLevel": "machine-only",
        "rules": [
            {"id": "step-down", "when": [{"type": "confidence", "below": 0.5}], "to": "observer"}
        ],
    }
    session = SessionState(autonomy_level=AutonomyLevel.MACHINE_ONLY)
    decision = policy(document).decide(context(ai_confidence=0.2), session)
    assert decision.direction is Role.AI
    assert "machine-only -> observer" in decision.reason


def test_invalid_document_raises():
    with pytest.raises(PolicySchemaError) as excinfo:
        DeclarativeHandoverPolicy({"rules": []})
    assert "initialLevel: required" in excinfo.value.errors


def test_keyword_construction():
    inline = DeclarativeHandoverPolicy(
        name="inline",
        initial_level="observer",
        rules=[{"when": [{"type": "risk", "above": 0.5}], "to": "operator"}],
    )
    assert inline.name == "inline"
    assert inline.initial_level is AutonomyLevel.OBSERVER


def test_plugin_spec_exposes_policy():
    spec = plugin_spec()
    assert spec.name == "yieldpoint"
    assert spec.provides["policy"]["declarative"] is DeclarativeHandoverPolicy


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "triage-adaptive.json"


def test_apply_moderators_maps_keys_and_bumps_version_once():
    bundle = load_policy(EXAMPLE)
    meta = OrganizationalMetaknowledge()
    updated = apply_moderators(meta, bundle.moderators)
    assert updated is meta
    assert meta.version == 1
    assert meta.ai_boundary["max_complexity"] == 0.8
    assert meta.handover_timing["fatigue_ceiling"] == 0.75
    assert meta.handover_timing["handover_overhead_budget"] == 3.0
    assert meta.expert_capability["max_steps_per_session"] == 6
    assert meta.max_ai_complexity() == 0.8
    assert meta.expert_session_limit() == 6
    assert meta.handover_overhead_budget() == 3.0


def test_apply_moderators_empty_keeps_version():
    meta = OrganizationalMetaknowledge()
    updated = apply_moderators(meta, {})
    assert updated.version == 0
    assert meta.summary()["version"] == 0


def test_loaded_bundle_feeds_declarative_policy():
    bundle = load_policy(EXAMPLE)
    declarative = DeclarativeHandoverPolicy(bundle.policy)
    decision = declarative.decide(context(risk=0.9), SessionState())
    assert decision.hand_over is True
    assert decision.direction is Role.EXPERT
