"""Hand-written validator for the shared handover-policy JSON format.

``ALLOWED_LEVELS`` and ``ALLOWED_TRIGGERS`` are the single source of truth; the
JSON Schema file must agree with them (locked by a test). The validator returns
a list of path-qualified errors instead of raising, so callers can choose how
to surface them.
"""

from __future__ import annotations

from typing import Any, Mapping

__all__ = [
    "ALLOWED_LEVELS",
    "ALLOWED_TRIGGERS",
    "MODERATOR_KEYS",
    "PolicySchemaError",
    "validate_policy",
]

#: Autonomy levels, aligned verbatim with yieldpoint.
ALLOWED_LEVELS: tuple[str, ...] = (
    "operator",
    "collaborator",
    "consultant",
    "approver",
    "observer",
    "machine-only",
)

#: Transfer trigger types. ``custom`` is a yieldpoint-only function trigger and
#: is deliberately not part of the serialisable format.
ALLOWED_TRIGGERS: tuple[str, ...] = (
    "confidence",
    "risk",
    "cost",
    "timeout",
    "human-request",
    "signal",
)

MODERATOR_KEYS: tuple[str, ...] = (
    "ai_boundary_max_complexity",
    "fatigue_ceiling",
    "expert_session_limit",
    "handover_overhead_budget",
)

_LEVEL_TRIGGERS = frozenset({"confidence", "risk", "cost"})


class PolicySchemaError(ValueError):
    """Raised when a policy document fails validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("invalid handover policy: " + "; ".join(self.errors))


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_level(value: Any, path: str, errors: list[str]) -> None:
    if value not in ALLOWED_LEVELS:
        errors.append(f"{path}: unknown autonomy level {value!r}")


def _check_triggers(triggers: Any, path: str, errors: list[str]) -> None:
    if not isinstance(triggers, list) or not triggers:
        errors.append(f"{path}: expected a non-empty array of triggers")
        return
    for index, trigger in enumerate(triggers):
        trigger_path = f"{path}[{index}]"
        if not isinstance(trigger, Mapping):
            errors.append(f"{trigger_path}: expected an object")
            continue
        trigger_type = trigger.get("type")
        if trigger_type == "custom":
            errors.append(
                f"{trigger_path}.type: custom triggers cannot be serialised; use a signal trigger"
            )
            continue
        if trigger_type not in ALLOWED_TRIGGERS:
            errors.append(f"{trigger_path}.type: unknown trigger type {trigger_type!r}")
            continue

        if trigger_type in _LEVEL_TRIGGERS:
            _check_bounds(
                trigger,
                trigger_path,
                errors,
                minimum=0.0,
                maximum=None if trigger_type == "cost" else 1.0,
            )
        elif trigger_type == "signal":
            name = trigger.get("name")
            if not isinstance(name, str) or not name:
                errors.append(f"{trigger_path}.name: expected a non-empty signal name")
            _check_bounds(trigger, trigger_path, errors)
        elif trigger_type == "timeout":
            after_ms = trigger.get("afterMs")
            if not _is_number(after_ms) or after_ms < 0:
                errors.append(f"{trigger_path}.afterMs: expected a non-negative number")


def _check_bounds(
    trigger: Mapping[str, Any],
    path: str,
    errors: list[str],
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> None:
    if "below" not in trigger and "above" not in trigger:
        errors.append(f"{path}: expected at least one of 'below' or 'above'")
        return
    for key in ("below", "above"):
        if key not in trigger:
            continue
        value = trigger[key]
        if not _is_number(value):
            errors.append(f"{path}.{key}: expected a number")
            continue
        too_small = minimum is not None and value < minimum
        too_large = maximum is not None and value > maximum
        if too_small or too_large:
            if maximum is None:
                errors.append(f"{path}.{key}: expected a number >= {minimum}")
            else:
                errors.append(f"{path}.{key}: expected a number in [{minimum}, {maximum}]")


def validate_policy(data: Any) -> list[str]:
    """Return every validation error, each prefixed with its JSON path."""
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return ["$: expected an object"]

    if "initialLevel" not in data:
        errors.append("initialLevel: required")
    else:
        _check_level(data.get("initialLevel"), "initialLevel", errors)

    rules = data.get("rules")
    if "rules" not in data:
        errors.append("rules: required")
    elif not isinstance(rules, list):
        errors.append("rules: expected an array")
    else:
        seen_ids: set[str] = set()
        for index, rule in enumerate(rules):
            rule_path = f"rules[{index}]"
            if not isinstance(rule, Mapping):
                errors.append(f"{rule_path}: expected an object")
                continue
            rule_id = rule.get("id")
            if rule_id is not None:
                if not isinstance(rule_id, str) or not rule_id:
                    errors.append(f"{rule_path}.id: expected a non-empty string")
                elif rule_id in seen_ids:
                    errors.append(f"{rule_path}.id: duplicate rule id {rule_id!r}")
                else:
                    seen_ids.add(rule_id)

            if "from" in rule:
                from_value = rule["from"]
                if from_value == "any":
                    pass
                elif isinstance(from_value, list):
                    if not from_value:
                        errors.append(f"{rule_path}.from: expected a non-empty array or 'any'")
                    for position, level in enumerate(from_value):
                        _check_level(level, f"{rule_path}.from[{position}]", errors)
                else:
                    errors.append(f"{rule_path}.from: expected an array of levels or 'any'")

            if "when" not in rule:
                errors.append(f"{rule_path}.when: required")
            else:
                _check_triggers(rule["when"], f"{rule_path}.when", errors)

            if "to" not in rule:
                errors.append(f"{rule_path}.to: required")
            else:
                _check_level(rule["to"], f"{rule_path}.to", errors)

            if "priority" in rule and not _is_number(rule["priority"]):
                errors.append(f"{rule_path}.priority: expected a number")

    if "moderators" in data:
        moderators = data["moderators"]
        if not isinstance(moderators, Mapping):
            errors.append("moderators: expected an object")
        else:
            _check_moderators(moderators, errors)

    return errors


def _check_moderators(moderators: Mapping[str, Any], errors: list[str]) -> None:
    for key in ("ai_boundary_max_complexity", "fatigue_ceiling"):
        if key in moderators:
            value = moderators[key]
            if not _is_number(value) or not 0.0 <= value <= 1.0:
                errors.append(f"moderators.{key}: expected a number in [0, 1]")
    if "expert_session_limit" in moderators:
        value = moderators["expert_session_limit"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            errors.append("moderators.expert_session_limit: expected a non-negative integer")
    if "handover_overhead_budget" in moderators:
        value = moderators["handover_overhead_budget"]
        if not _is_number(value) or value < 0:
            errors.append("moderators.handover_overhead_budget: expected a non-negative number")
