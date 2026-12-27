"""Conversion between the shared document and yieldpoint's HandoverPolicy."""

from __future__ import annotations

from typing import Any, Mapping

from .policy import DeclarativeHandoverPolicy
from .validate import PolicySchemaError, validate_policy

__all__ = ["from_yieldpoint", "to_yieldpoint"]


def to_yieldpoint(policy_or_dict: Any) -> dict[str, Any]:
    """Normalise a shared policy into a camelCase yieldpoint document.

    ``moderators`` is dropped (yieldpoint does not know the key), missing
    ``from`` becomes ``"any"``, missing ids become ``rule-<index>`` and every
    rule gets an explicit ``priority``.
    """
    if isinstance(policy_or_dict, DeclarativeHandoverPolicy):
        data: Mapping[str, Any] = policy_or_dict.policy
    elif isinstance(policy_or_dict, Mapping):
        data = policy_or_dict
    else:
        raise TypeError("expected a DeclarativeHandoverPolicy or a mapping")

    output: dict[str, Any] = {}
    if "name" in data:
        output["name"] = data["name"]
    output["initialLevel"] = data["initialLevel"]
    rules: list[dict[str, Any]] = []
    for index, rule in enumerate(data.get("rules", [])):
        rules.append(
            {
                "id": rule.get("id") or f"rule-{index}",
                "from": rule.get("from", "any"),
                "when": [dict(trigger) for trigger in rule.get("when", [])],
                "to": rule["to"],
                "priority": rule.get("priority", 0),
            }
        )
    output["rules"] = rules
    return output


def from_yieldpoint(data: Mapping[str, Any]) -> DeclarativeHandoverPolicy:
    """Build a Crusaders policy from a yieldpoint document.

    ``custom`` triggers cannot be represented in JSON, so they raise
    :class:`PolicySchemaError`.
    """
    if not isinstance(data, Mapping):
        raise PolicySchemaError(["$: expected an object"])
    errors = validate_policy(data)
    if errors:
        raise PolicySchemaError(errors)
    return DeclarativeHandoverPolicy(dict(data))
