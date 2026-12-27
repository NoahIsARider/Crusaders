"""A Crusaders ``Expert`` backed by the SphinxGo approval queue.

The human does not type a quality score here: they approve, amend or reject a
Sphinx request. The returned ``quality_estimate`` is therefore a gate outcome
(approved or not), not an estimate of expert competence. Keep that distinction
in mind when interpreting downstream metrics.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Mapping, Optional, Sequence

from crusaders import AgentDecision, Role, StepSpec

from .client import SphinxClient

DEFAULT_RISK_BANDS: tuple[tuple[float, str], ...] = (
    (0.25, "low"),
    (0.5, "medium"),
    (0.75, "high"),
)

_APPROVED = frozenset({"approved", "auto_approved"})
_REJECTED = frozenset({"rejected", "auto_rejected", "cancelled"})


class SphinxExpert:
    """Satisfies the ``Expert`` protocol by asking Sphinx for a decision.

    Parameters
    ----------
    client:
        Pre-built client. When omitted a client is created from ``base_url``.
    risk_bands:
        Ascending ``(upper_bound, risk_level)`` pairs. A step whose risk
        exceeds the last bound is ``critical``.
    time_scale:
        Divides the observed wall-clock latency before it enters the
        simulation, so a slow human approval can be compressed or stretched.
    """

    def __init__(
        self,
        client: Optional[SphinxClient] = None,
        base_url: Optional[str] = None,
        agent_id: str = "crusaders",
        framework: str = "crusaders",
        session_id: Optional[str] = None,
        wait_timeout_s: float = 300.0,
        poll_interval_s: float = 1.0,
        risk_bands: Optional[Sequence[tuple[float, str]]] = None,
        time_scale: float = 1.0,
        quality_when_approved: float = 1.0,
        quality_when_rejected: float = 0.0,
    ) -> None:
        if time_scale <= 0:
            raise ValueError("time_scale must be positive")
        if client is not None:
            self.client = client
        else:
            self.client = SphinxClient(base_url=base_url)
        self.base_url = base_url or self.client.base_url
        self.agent_id = agent_id
        self.framework = framework
        self.session_id = session_id or self._new_session_id()
        self.wait_timeout_s = float(wait_timeout_s)
        self.poll_interval_s = float(poll_interval_s)
        self.risk_bands = tuple(risk_bands or DEFAULT_RISK_BANDS)
        self.time_scale = float(time_scale)
        self.quality_when_approved = float(quality_when_approved)
        self.quality_when_rejected = float(quality_when_rejected)
        self._last_request_ref: Optional[str] = None

    # -- session ---------------------------------------------------------------

    @staticmethod
    def _new_session_id() -> str:
        return "crusaders-" + uuid.uuid4().hex[:8]

    def new_session(self) -> str:
        """Start a fresh Sphinx session and return its id."""
        self.session_id = self._new_session_id()
        self._last_request_ref = None
        return self.session_id

    @property
    def last_request_ref(self) -> Optional[str]:
        return self._last_request_ref

    # -- Expert protocol -------------------------------------------------------

    def risk_level_for(self, risk: float) -> str:
        for upper_bound, level in self.risk_bands:
            if risk <= upper_bound:
                return level
        return "critical"

    def act(self, step: StepSpec, session: Any) -> AgentDecision:
        """Create a Sphinx request for the step and wait for the human."""
        started = time.monotonic()
        action_payload: dict[str, Any] = {
            "step_id": step.id,
            "description": step.description,
            "complexity": round(step.complexity, 4),
            "risk": round(step.risk, 4),
            "session": {
                "step_index": session.step_index,
                "fatigue": round(session.fatigue, 4),
                "cognitive_load": round(session.cognitive_load, 4),
                "expert_steps": session.expert_steps,
            },
        }
        metadata = {
            "step_id": step.id,
            "complexity": step.complexity,
            "risk": step.risk,
            "crusaders_session": self.session_id,
        }
        created = self.client.create_request(
            agent_id=self.agent_id,
            title=f"{step.id}: {step.description}"[:200],
            action_payload=action_payload,
            description=step.description,
            session_id=self.session_id,
            framework=self.framework,
            risk_level=self.risk_level_for(step.risk),
            priority=1,
            requester=self.agent_id,
            metadata=metadata,
        )
        self._last_request_ref = created.get("ref")

        waited = self.client.wait_for_decision(
            created.get("id") or created.get("ref"),
            timeout_s=self.wait_timeout_s,
            poll_interval_s=self.poll_interval_s,
        )
        body: Mapping[str, Any] = waited.request
        status = "timeout" if waited.timed_out else str(body.get("status", "unknown"))
        latency = max(0.0, (time.monotonic() - started) / self.time_scale)

        payload = body.get("decision_payload")
        amended = payload is not None and payload != action_payload
        request_meta = {
            "sphinx_request_id": body.get("id") or created.get("id"),
            "sphinx_ref": body.get("ref") or created.get("ref"),
            "sphinx_status": status,
        }

        if status in _APPROVED:
            return self._decision(
                step,
                action="sphinx_approved",
                content=payload if payload is not None else action_payload,
                confidence=self.quality_when_approved,
                quality=self.quality_when_approved,
                latency=latency,
                metadata={
                    **request_meta,
                    "amended": amended,
                    "reviewer_id": body.get("reviewer_id"),
                    "sphinx_latency": latency,
                },
            )
        if status in _REJECTED:
            return self._decision(
                step,
                action="sphinx_rejected",
                content=payload if payload is not None else action_payload,
                confidence=self.quality_when_rejected,
                quality=self.quality_when_rejected,
                latency=latency,
                metadata={
                    **request_meta,
                    "amended": amended,
                    "reviewer_id": body.get("reviewer_id"),
                    "sphinx_latency": latency,
                },
            )
        return self._decision(
            step,
            action="sphinx_timeout",
            content=action_payload,
            confidence=0.0,
            quality=0.0,
            latency=latency,
            metadata=request_meta,
        )

    def _decision(
        self,
        step: StepSpec,
        *,
        action: str,
        content: Any,
        confidence: float,
        quality: float,
        latency: float,
        metadata: Mapping[str, Any],
    ) -> AgentDecision:
        return AgentDecision(
            role=Role.EXPERT,
            step_id=step.id,
            action=action,
            content=content,
            confidence=confidence,
            quality_estimate=quality,
            latency=latency,
            metadata=metadata,
        )


__all__ = ["DEFAULT_RISK_BANDS", "SphinxExpert"]
