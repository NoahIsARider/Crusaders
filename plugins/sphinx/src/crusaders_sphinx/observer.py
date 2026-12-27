"""Capture-chain observer for SphinxGo.

``SphinxObserver`` can be passed to ``HMCFramework.add_observer`` or called
directly as ``observer(event, context)``. Handover events are buffered and
flushed to ``POST /api/capture``; step outcomes are recorded through
``record_outcome`` from ``after_step``.
"""

from __future__ import annotations

import uuid
from typing import Any, Optional

from crusaders import HandoverEvent, StepContext, TaskOutcome

from .client import SphinxClient, SphinxError


class SphinxObserver:
    """Buffer handover and step events, then write them to the capture chain."""

    def __init__(
        self,
        client: Optional[SphinxClient] = None,
        base_url: Optional[str] = None,
        agent_id: str = "crusaders",
        session_id: Optional[str] = None,
        flush_size: int = 50,
    ) -> None:
        if flush_size < 1:
            raise ValueError("flush_size must be at least 1")
        self.client = client or SphinxClient(base_url=base_url)
        self.agent_id = agent_id
        self.session_id = session_id or "crusaders-" + uuid.uuid4().hex[:8]
        self.flush_size = int(flush_size)
        self._buffer: list[dict[str, Any]] = []
        self.sent = 0
        self.last_sequence: Optional[int] = None

    # -- observer protocol -----------------------------------------------------

    def __call__(self, event: HandoverEvent, context: StepContext) -> None:
        task_id = context.task.id
        self._buffer.append(
            {
                "event_type": "state_change",
                "event_name": "handover",
                "input_payload": {
                    "direction": event.direction.value,
                    "trigger": event.trigger.value,
                    "step_id": event.step_id,
                },
                "output_payload": {
                    "reason": event.reason,
                    "outcome": event.outcome.value,
                },
                "metadata": {
                    "framework": task_id,
                    "duration": event.duration,
                    "task_id": task_id,
                },
                "status": "ok",
            }
        )
        if len(self._buffer) >= self.flush_size:
            self.flush()

    def record_outcome(self, outcome: TaskOutcome) -> None:
        """Append one ``tool_call`` event per step decision.

        Call this from ``HMCFramework.after_step`` (or after a run) so the
        capture chain contains both handovers and per-step decisions.
        """
        for step_outcome in outcome.step_outcomes:
            decision = step_outcome.decision
            self._buffer.append(
                {
                    "event_type": "tool_call",
                    "event_name": "step_decision",
                    "input_payload": {
                        "step_id": step_outcome.step.id,
                        "complexity": step_outcome.step.complexity,
                        "risk": step_outcome.step.risk,
                    },
                    "output_payload": {
                        "controller": step_outcome.controller.value,
                        "action": decision.action,
                        "confidence": decision.confidence,
                        "quality_estimate": decision.quality_estimate,
                        "latency": decision.latency,
                        "passed": step_outcome.passed,
                    },
                    "metadata": {"task_id": outcome.task.id},
                    "status": "ok",
                }
            )
        if len(self._buffer) >= self.flush_size:
            self.flush()

    # -- capture chain ---------------------------------------------------------

    @property
    def buffered(self) -> int:
        return len(self._buffer)

    def flush(self) -> int:
        """Send buffered events and return how many were accepted."""
        if not self._buffer:
            return 0
        batch = self._buffer
        response = self.client.capture(self.agent_id, self.session_id, batch)
        received = int(response.get("received", 0))
        if received != len(batch):
            raise SphinxError(
                None,
                f"capture received {received} of {len(batch)} events",
                "/api/capture",
            )
        self.sent += len(batch)
        last = response.get("last")
        if isinstance(last, int):
            self.last_sequence = last
        self._buffer = []
        return received

    def verify(self) -> dict[str, Any]:
        """Ask Sphinx to verify the hash chain for this session."""
        return self.client.verify_chain(self.agent_id, self.session_id)
