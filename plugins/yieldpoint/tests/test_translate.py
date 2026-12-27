"""Tests for translation between the shared format and yieldpoint."""

import pytest

from crusaders_yieldpoint import (
    DeclarativeHandoverPolicy,
    PolicySchemaError,
    from_yieldpoint,
    to_yieldpoint,
)


def test_to_yieldpoint_fills_defaults_and_drops_moderators():
    document = {
        "name": "demo",
        "initialLevel": "observer",
        "rules": [{"when": [{"type": "risk", "above": 0.5}], "to": "operator"}],
        "moderators": {"fatigue_ceiling": 0.7},
    }
    translated = to_yieldpoint(document)
    assert translated == {
        "name": "demo",
        "initialLevel": "observer",
        "rules": [
            {
                "id": "rule-0",
                "from": "any",
                "when": [{"type": "risk", "above": 0.5}],
                "to": "operator",
                "priority": 0,
            }
        ],
    }


def test_to_yieldpoint_accepts_policy_object():
    policy = DeclarativeHandoverPolicy(
        {
            "initialLevel": "consultant",
            "rules": [
                {
                    "id": "keep",
                    "from": ["observer"],
                    "when": [{"type": "confidence", "below": 0.3}],
                    "to": "collaborator",
                    "priority": 2,
                }
            ],
        }
    )
    translated = to_yieldpoint(policy)
    assert translated["rules"][0] == {
        "id": "keep",
        "from": ["observer"],
        "when": [{"type": "confidence", "below": 0.3}],
        "to": "collaborator",
        "priority": 2,
    }


def test_from_yieldpoint_builds_policy():
    document = {
        "name": "from-js",
        "initialLevel": "approver",
        "rules": [
            {
                "id": "risk",
                "when": [{"type": "risk", "above": 0.7}],
                "to": "operator",
                "priority": 3,
            }
        ],
    }
    policy = from_yieldpoint(document)
    assert isinstance(policy, DeclarativeHandoverPolicy)
    assert policy.name == "from-js"
    assert policy.initial_level.value == "approver"


def test_custom_trigger_raises():
    document = {
        "initialLevel": "observer",
        "rules": [
            {"when": [{"type": "custom", "test": "() => true"}], "to": "operator"}
        ],
    }
    with pytest.raises(PolicySchemaError) as excinfo:
        from_yieldpoint(document)
    assert any("custom triggers cannot be serialised" in error for error in excinfo.value.errors)


def test_non_mapping_raises():
    with pytest.raises(PolicySchemaError):
        from_yieldpoint([])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        to_yieldpoint(42)
