"""Pure rule evaluation shared with the conformance tests.

The semantics mirror yieldpoint's engine:

* rules are ordered by ``priority`` descending, then declaration order;
* every trigger in ``when`` must hold;
* ``below`` is a strict ``<`` and ``above`` is a strict ``>``;
* ``timeout`` fires when ``elapsed_ms >= afterMs``;
* ``human-request`` fires when ``signals["humanRequest"] is True``;
* a missing signal does not satisfy a trigger (it is not treated as zero).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

__all__ = ["Match", "evaluate_rules"]


@dataclass(frozen=True)
class Match:
    """The winning rule for one evaluation."""

    rule_id: str
    to: str
    priority: float
    rank: int


def _priority(rule: Mapping[str, Any]) -> float:
    value = rule.get("priority", 0)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _level_value(level: Any) -> str:
    return getattr(level, "value", str(level))


def _from_allows(from_value: Any, current_level: str) -> bool:
    if from_value is None or from_value == "any":
        return True
    if isinstance(from_value, (list, tuple)):
        return current_level in {_level_value(item) for item in from_value}
    return False


def _matches(
    trigger: Mapping[str, Any],
    signals: Mapping[str, Any],
    elapsed_ms: float,
) -> bool:
    trigger_type = trigger.get("type")
    if trigger_type == "timeout":
        after_ms = trigger.get("afterMs")
        return isinstance(after_ms, (int, float)) and elapsed_ms >= float(after_ms)
    if trigger_type == "human-request":
        return signals.get("humanRequest") is True
    if trigger_type == "signal":
        value = signals.get(trigger.get("name"))
    elif trigger_type in {"confidence", "risk", "cost"}:
        value = signals.get(trigger_type)
    else:
        return False
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    if "below" in trigger and not value < float(trigger["below"]):
        return False
    if "above" in trigger and not value > float(trigger["above"]):
        return False
    return True


def evaluate_rules(
    policy_dict: Mapping[str, Any],
    current_level: Any,
    signals: Mapping[str, Any],
    elapsed_ms: float,
) -> Optional[Match]:
    """Return the highest-priority matching rule, or ``None``."""
    rules = policy_dict.get("rules", [])
    level = _level_value(current_level)
    ordered = sorted(
        enumerate(rules),
        key=lambda pair: (-_priority(pair[1]), pair[0]),
    )
    for index, rule in ordered:
        if not _from_allows(rule.get("from", "any"), level):
            continue
        triggers = rule.get("when", [])
        if triggers and all(_matches(trigger, signals, elapsed_ms) for trigger in triggers):
            return Match(
                rule_id=str(rule.get("id") or f"rule-{index}"),
                to=str(rule.get("to")),
                priority=_priority(rule),
                rank=index,
            )
    return None
