"""Shared domain types for Crusaders.

The vocabulary here mirrors the organisational-level theory the platform is
built around:

    Organisation meta-knowledge (moderator)
        -> Human-Machine Collaboration framework (IV: dynamic power handover)
        -> Mediators (fatigue, decision time, handover accuracy, ...)
        -> Performance (quality, efficiency, safety)
        -> SECI feedback (-> updated meta-knowledge)

The role of ``types.py`` is to give framework authors one small, stable set of
objects they can extend without fighting the platform.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional


class Role(str, Enum):
    """Who holds the wheel at a given moment."""

    AI = "ai"
    EXPERT = "expert"

    @property
    def counterpart(self) -> "Role":
        return Role.EXPERT if self is Role.AI else Role.AI


class AutonomyLevel(str, Enum):
    """Shared five-level autonomy scale used across the Landslide stack.

    The string values match ``yieldpoint`` verbatim (and the first five levels
    match SlimeMold's ``autonomy.py``), so a level can travel between the
    Crusaders core, a declarative handover policy and a yieldpoint engine
    without translation tables.

    ``score`` is the ordinal position on the scale, 0 (most human control) to
    5 (no human involvement). Note that the level is not a role: an
    *approver* still lets the AI produce the output, so it maps to ``Role.AI``
    in Crusaders. Human sign-off is modelled as a separate expert step.
    """

    OPERATOR = "operator"
    COLLABORATOR = "collaborator"
    CONSULTANT = "consultant"
    APPROVER = "approver"
    OBSERVER = "observer"
    MACHINE_ONLY = "machine-only"

    @property
    def score(self) -> int:
        """Ordinal position on the scale, 0..5."""
        return _AUTONOMY_ORDER.index(self)


_AUTONOMY_ORDER: tuple[AutonomyLevel, ...] = (
    AutonomyLevel.OPERATOR,
    AutonomyLevel.COLLABORATOR,
    AutonomyLevel.CONSULTANT,
    AutonomyLevel.APPROVER,
    AutonomyLevel.OBSERVER,
    AutonomyLevel.MACHINE_ONLY,
)

#: Levels where the human produces the output themselves.
HUMAN_CONTROLLED_LEVELS: frozenset[AutonomyLevel] = frozenset(
    {AutonomyLevel.OPERATOR, AutonomyLevel.COLLABORATOR, AutonomyLevel.CONSULTANT}
)

#: Levels where the human supervises rather than produces.
HUMAN_IN_THE_LOOP_LEVELS: frozenset[AutonomyLevel] = frozenset(
    {AutonomyLevel.APPROVER, AutonomyLevel.OBSERVER}
)

_LEVEL_TO_ROLE: dict[AutonomyLevel, "Role"] = {
    AutonomyLevel.OPERATOR: Role.EXPERT,
    AutonomyLevel.COLLABORATOR: Role.EXPERT,
    AutonomyLevel.CONSULTANT: Role.EXPERT,
    AutonomyLevel.APPROVER: Role.AI,
    AutonomyLevel.OBSERVER: Role.AI,
    AutonomyLevel.MACHINE_ONLY: Role.AI,
}

_ROLE_TO_LEVEL: dict["Role", AutonomyLevel] = {
    Role.EXPERT: AutonomyLevel.COLLABORATOR,
    Role.AI: AutonomyLevel.OBSERVER,
}


def _coerce_level(level: AutonomyLevel | str) -> AutonomyLevel:
    if isinstance(level, AutonomyLevel):
        return level
    try:
        return AutonomyLevel(level)
    except ValueError as exc:
        raise ValueError(f"unknown autonomy level: {level!r}") from exc


def role_for_level(level: AutonomyLevel | str) -> Role:
    """Map an autonomy level to the role that produces the output.

    Mapping is intentionally not invertible: ``operator``, ``collaborator``
    and ``consultant`` all mean the human produces the work, while
    ``approver``, ``observer`` and ``machine-only`` mean the AI does and the
    human only signs off or watches. ``level_for_role`` is therefore an
    inference, not an inverse.
    """
    return _LEVEL_TO_ROLE[_coerce_level(level)]


def level_for_role(role: Role) -> AutonomyLevel:
    """Infer a representative level from the controlling role.

    ``Role.EXPERT`` becomes ``collaborator`` and ``Role.AI`` becomes
    ``observer``. Use this only when no explicit level is recorded; a session
    that carries ``autonomy_level`` should prefer it.
    """
    if not isinstance(role, Role):
        raise ValueError(f"unknown role: {role!r}")
    return _ROLE_TO_LEVEL[role]


class HandoverDirection(str, Enum):
    """Direction of a power handover event."""

    AI_TO_EXPERT = "ai->expert"
    EXPERT_TO_AI = "expert->ai"


class HandoverTrigger(str, Enum):
    """What caused a handover to happen."""

    POLICY = "policy"                 # a configured policy fired
    EXPERT_CALLBACK = "expert_callback"  # the human pulled the work back
    AI_ESCALATION = "ai_escalation"   # the AI asked for help
    SCHEDULED = "scheduled"           # fixed cadence in the framework
    EXCEPTION = "exception"           # unexpected condition


class HandoverOutcome(str, Enum):
    """Whether a handover event succeeded."""

    SUCCESS = "success"
    FAILED = "failed"
    REDIRECTED = "redirected"


class HandoverState(str, Enum):
    """Global controller state of the framework at any instant."""

    AI_CONTROL = "ai_control"
    EXPERT_CONTROL = "expert_control"
    TRANSFERRING = "transferring"


@dataclass
class StepSpec:
    """A single unit of work in a task. Keep it small and pure data."""

    id: str
    description: str
    complexity: float = 0.5   # 0..1, difficulty of the step
    risk: float = 0.0         # 0..1, severity if the step is mishandled
    requires_expert: bool = False  # hard constraint, cannot be delegated

    def __post_init__(self) -> None:
        self.complexity = _clamp01(self.complexity, "complexity")
        self.risk = _clamp01(self.risk, "risk")


@dataclass
class TaskSpec:
    """A sequence of steps forming one complete job."""

    id: str
    title: str
    steps: list[StepSpec] = field(default_factory=list)
    ideal_time: Optional[float] = None  # best-known duration, for efficiency

    def add_step(self, spec: StepSpec) -> "TaskSpec":
        self.steps.append(spec)
        return self

    @property
    def total_risk(self) -> float:
        return sum(s.risk for s in self.steps)


@dataclass
class AgentDecision:
    """Output produced by one role (AI or expert) for one step.

    ``latency`` is in seconds. ``confidence`` and ``quality_estimate`` are in
    0..1. A real AI adapter will typically produce these from the model; a
    simulated expert produces them from a competence profile.
    """

    role: Role
    step_id: str
    action: str
    content: Any = None
    confidence: float = 0.5
    quality_estimate: float = 0.5
    latency: float = 0.0
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class StepContext:
    """Snapshot handed to policies and roles for one step."""

    task: TaskSpec
    step: StepSpec
    index: int
    state: dict[str, Any] = field(default_factory=dict)
    current_controller: Role = Role.AI
    expert_load: float = 0.0   # fatigue / cognitive load of the human so far
    ai_confidence: float = 0.5

    @property
    def step_id(self) -> str:
        return self.step.id


@dataclass
class SessionSnapshot:
    """Immutable view of mediator state at the end of one step."""

    cognitive_load: float = 0.0
    fatigue: float = 0.0
    expert_steps: int = 0
    ai_steps: int = 0
    ai_active_seconds: float = 0.0
    expert_active_seconds: float = 0.0
    overhead_seconds: float = 0.0


@dataclass
class StepOutcome:
    """Result of processing one step."""

    step: StepSpec
    decision: AgentDecision
    controller: Role
    handovers: list["HandoverEvent"] = field(default_factory=list)
    passed: bool = True
    note: str = ""
    session: Optional["SessionSnapshot"] = None


@dataclass
class HandoverEvent:
    """A single power-handover event. Everything observable happens through
    these events, so tracing + mediator computation can be derived uniformly.
    """

    timestamp: float
    direction: HandoverDirection
    trigger: HandoverTrigger
    step_id: str
    reason: str
    outcome: HandoverOutcome = HandoverOutcome.SUCCESS
    context_snapshot: Mapping[str, Any] = field(default_factory=dict)
    duration: float = 0.0  # handover overhead in seconds
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"<HandoverEvent {self.timestamp:.2f}s {self.direction.value} "
            f"trigger={self.trigger.value} outcome={self.outcome.value} "
            f"step={self.step_id}>"
        )


@dataclass
class TaskOutcome:
    """Final result of running a whole task through a framework."""

    task: TaskSpec
    step_outcomes: list[StepOutcome] = field(default_factory=list)
    events: list[HandoverEvent] = field(default_factory=list)
    elapsed: float = 0.0
    expert_active_seconds: float = 0.0
    ai_active_seconds: float = 0.0
    successful: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def n_steps(self) -> int:
        return len(self.step_outcomes)

    @property
    def passed_steps(self) -> int:
        return sum(1 for s in self.step_outcomes if s.passed)

    @property
    def n_handovers(self) -> int:
        return len(self.events)

    def last_event(self) -> Optional[HandoverEvent]:
        return self.events[-1] if self.events else None


def _clamp01(value: float, name: str) -> float:
    if value < 0.0 or value > 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {value}")
    return float(value)
