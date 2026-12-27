"""Tests for the hand-written policy validator and schema consistency."""

import json
from pathlib import Path

import pytest

from crusaders_yieldpoint import (
    ALLOWED_LEVELS,
    ALLOWED_TRIGGERS,
    PolicySchemaError,
    load_policy,
    validate_policy,
)

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "crusaders_yieldpoint"
    / "schema"
    / "handover-policy.schema.json"
)
EXAMPLE_PATH = Path(__file__).resolve().parents[1] / "examples" / "triage-adaptive.json"


def valid_document() -> dict:
    return {
        "name": "demo",
        "initialLevel": "consultant",
        "rules": [
            {
                "id": "risk-gate",
                "from": "any",
                "when": [{"type": "risk", "above": 0.6}],
                "to": "operator",
                "priority": 10,
            }
        ],
    }


def test_valid_example_passes():
    bundle = load_policy(EXAMPLE_PATH)
    assert bundle.policy["initialLevel"] == "consultant"
    assert set(bundle.moderators) == {
        "ai_boundary_max_complexity",
        "fatigue_ceiling",
        "expert_session_limit",
        "handover_overhead_budget",
    }
    assert validate_policy(bundle.policy) == []


def test_schema_matches_code_constants():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    level_enum = schema["$defs"]["level"]["enum"]
    trigger_enum = schema["$defs"]["triggerType"]["enum"]
    assert tuple(level_enum) == ALLOWED_LEVELS
    assert tuple(trigger_enum) == ALLOWED_TRIGGERS
    assert "custom" not in trigger_enum


def test_missing_initial_level():
    document = valid_document()
    document.pop("initialLevel")
    assert validate_policy(document) == ["initialLevel: required"]


def test_unknown_initial_level():
    document = valid_document()
    document["initialLevel"] = "autopilot"
    errors = validate_policy(document)
    assert errors == ["initialLevel: unknown autonomy level 'autopilot'"]


def test_unknown_from_level_is_path_qualified():
    document = valid_document()
    document["rules"][0]["from"] = ["observer", "robot"]
    errors = validate_policy(document)
    assert errors == ["rules[0].from[1]: unknown autonomy level 'robot'"]


def test_empty_when_and_missing_to():
    document = valid_document()
    document["rules"][0]["when"] = []
    document["rules"][0].pop("to")
    errors = validate_policy(document)
    assert "rules[0].when: expected a non-empty array of triggers" in errors
    assert "rules[0].to: required" in errors


def test_custom_trigger_is_rejected_clearly():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "custom", "test": "() => true"}]
    errors = validate_policy(document)
    assert len(errors) == 1
    assert "custom triggers cannot be serialised" in errors[0]


def test_unknown_trigger_type():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "vibes", "below": 0.5}]
    errors = validate_policy(document)
    assert errors == ["rules[0].when[0].type: unknown trigger type 'vibes'"]


def test_trigger_needs_a_bound():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "confidence"}]
    errors = validate_policy(document)
    assert errors == ["rules[0].when[0]: expected at least one of 'below' or 'above'"]


def test_threshold_range():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "confidence", "below": 1.5}]
    assert validate_policy(document)


def test_timeout_requires_after_ms():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "timeout"}]
    errors = validate_policy(document)
    assert errors == ["rules[0].when[0].afterMs: expected a non-negative number"]


def test_signal_requires_name():
    document = valid_document()
    document["rules"][0]["when"] = [{"type": "signal", "above": 1}]
    errors = validate_policy(document)
    assert errors == ["rules[0].when[0].name: expected a non-empty signal name"]


def test_duplicate_rule_ids():
    document = valid_document()
    document["rules"].append(
        {"id": "risk-gate", "when": [{"type": "risk", "above": 0.9}], "to": "operator"}
    )
    errors = validate_policy(document)
    assert errors == ["rules[1].id: duplicate rule id 'risk-gate'"]


def test_priority_must_be_numeric():
    document = valid_document()
    document["rules"][0]["priority"] = "high"
    errors = validate_policy(document)
    assert errors == ["rules[0].priority: expected a number"]


def test_moderator_ranges():
    document = valid_document()
    document["moderators"] = {
        "ai_boundary_max_complexity": 2,
        "fatigue_ceiling": 0.5,
        "expert_session_limit": -1,
        "handover_overhead_budget": -2,
    }
    errors = validate_policy(document)
    assert "moderators.ai_boundary_max_complexity: expected a number in [0, 1]" in errors
    assert "moderators.expert_session_limit: expected a non-negative integer" in errors
    assert "moderators.handover_overhead_budget: expected a non-negative number" in errors


def test_non_object_document():
    assert validate_policy([]) == ["$: expected an object"]


def test_policy_schema_error_carries_all_errors():
    document = {"initialLevel": "nope", "rules": "not-a-list"}
    errors = validate_policy(document)
    with pytest.raises(PolicySchemaError) as excinfo:
        raise PolicySchemaError(errors)
    assert excinfo.value.errors == errors
    assert len(errors) == 2
