"""A Crusaders policy driven by a shared handover-policy document.

Time notes:

* Crusaders time is *simulated* time (decision latencies plus handover
  overhead), so ``timeout`` triggers fire on simulated seconds, not wall clock.
* ``cost`` is proxied by the session's human fatigue: the cost of asking a
  person to step in.
* A rule may change the autonomy level while keeping the same controlling
  role. The framework only emits a handover event when the role changes, so
  such level changes are recorded in ``PolicyDecision.reason`` instead.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from crusaders import (
    AutonomyLevel,
    HandoverPolicy,
    HandoverTrigger,
    PolicyDecision,
    Role,
    SessionState,
    StepContext,
    level_for_role,
    role_for_level,
)

from .rules import evaluate_rules
from .validate import PolicySchemaError, validate_policy

__all__ = ["DeclarativeHandoverPolicy"]


class DeclarativeHandoverPolicy(HandoverPolicy):
    """Evaluate a JSON handover policy against each step."""

    name = "declarative"

    def __init__(
        self,
        policy: Optional[Mapping[str, Any]] = None,
        *,
        name: Optional[str] = None,
        initial_level: Optional[str] = None,
        rules: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> None:
        super().__init__()
        if policy is None:
            data: dict[str, Any] = {
                "initialLevel": initial_level,
                "rules": [dict(rule) for rule in (rules or [])],
            }
            if name:
                data["name"] = name
        elif isinstance(policy, Mapping):
            data = dict(policy)
        else:
            raise TypeError("policy must be a mapping or omitted in favour of initial_level/rules")

        errors = validate_policy(data)
        if errors:
            raise PolicySchemaError(errors)

        self.policy = data
        self.name = name or data.get("name") or "declarative"
        self.initial_level = AutonomyLevel(data["initialLevel"])

    def decide(self, step: StepContext, session: SessionState) -> PolicyDecision:
        if step.step.requires_expert:
            return PolicyDecision(True, Role.EXPERT, reason="step requires expert")

        level = session.autonomy_level or level_for_role(session.current_controller)
        signals: dict[str, Any] = {
            "confidence": step.ai_confidence,
            "risk": step.step.risk,
            "cost": session.fatigue,
            "humanRequest": bool(step.state.get("human_request", False)),
        }
        extra = step.state.get("signals", {})
        if isinstance(extra, Mapping):
            for key, value in extra.items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    signals[key] = float(value)

        elapsed_ms = (
            session.ai_active_seconds + session.expert_active_seconds + session.overhead_seconds
        ) * 1000.0
        match = evaluate_rules(self.policy, level, signals, elapsed_ms)
        if match is None:
            return PolicyDecision(False, None, reason="no rule matched")

        target = AutonomyLevel(match.to)
        session.autonomy_level = target
        return PolicyDecision(
            True,
            role_for_level(target),
            HandoverTrigger.POLICY,
            reason=f"rule {match.rule_id}: {level.value} -> {target.value}",
        )
