"""Crusaders - a scaffold for designing, running and evaluating
Human-Machine Collaboration frameworks driven by dynamic power handover.

Quick start::

    from crusaders import HMCFramework, TaskSpec, StepSpec, SimulationRunner

    class MyFramework(HMCFramework):
        def decide_handover(self, step, session):
            return HandoverDecision(Role.EXPERT if step.step.risk > 0.5 else Role.AI)

    task = TaskSpec("t1", "demo").add_step(StepSpec("s1", "do something", risk=0.8))
    report = SimulationRunner(MyFramework()).evaluate_tasks([task])
    print(report.to_markdown())
"""

from __future__ import annotations

from .adapters import AIModel, Expert, OpenAIAdapter, RuleBasedAI, SimulatedExpert
from .core.types import (
    HUMAN_CONTROLLED_LEVELS,
    HUMAN_IN_THE_LOOP_LEVELS,
    AgentDecision,
    AutonomyLevel,
    HandoverDirection,
    HandoverEvent,
    HandoverOutcome,
    HandoverState,
    HandoverTrigger,
    Role,
    SessionSnapshot,
    StepContext,
    StepOutcome,
    StepSpec,
    TaskOutcome,
    TaskSpec,
    level_for_role,
    role_for_level,
)
from .framework import HMCFramework, HandoverDecision
from .mediators import (
    CognitiveLoadMediator,
    DecisionTimeMediator,
    FatigueMediator,
    HandoverAccuracyMediator,
    MediatorBase,
    MediatorRegistry,
    MetricResult,
)
from .metaknowledge import OrganizationalMetaknowledge, RiskResponsibility
from .observability import EvaluationReport, RunResult, TraceRecorder
from .performance import (
    EfficiencyMetric,
    MetricSet,
    PerformanceMetric,
    QualityMetric,
    SafetyMetric,
)
from .policies import (
    AlwaysAI,
    AlwaysExpert,
    CompositePolicy,
    ConfidencePolicy,
    HandoverPolicy,
    LoadAwarePolicy,
    PolicyDecision,
    RiskGatePolicy,
    SessionState,
)
from .plugins import (
    CAPABILITIES,
    PluginError,
    PluginInfo,
    PluginRegistry,
    PluginSpec,
    load_plugins,
)
from .runner import SimulationRunner
from .seci import KnowledgeUpdate, Lesson, SECIEngine

__version__ = "0.3.0"

__all__ = [
    "AIModel",
    "AgentDecision",
    "AlwaysAI",
    "AlwaysExpert",
    "AutonomyLevel",
    "CAPABILITIES",
    "CognitiveLoadMediator",
    "CompositePolicy",
    "ConfidencePolicy",
    "DecisionTimeMediator",
    "EfficiencyMetric",
    "EvaluationReport",
    "Expert",
    "FatigueMediator",
    "HMCFramework",
    "HUMAN_CONTROLLED_LEVELS",
    "HUMAN_IN_THE_LOOP_LEVELS",
    "HandoverAccuracyMediator",
    "HandoverDecision",
    "HandoverDirection",
    "HandoverEvent",
    "HandoverOutcome",
    "HandoverPolicy",
    "HandoverState",
    "HandoverTrigger",
    "KnowledgeUpdate",
    "Lesson",
    "LoadAwarePolicy",
    "MediatorBase",
    "MediatorRegistry",
    "MetricResult",
    "MetricSet",
    "OpenAIAdapter",
    "OrganizationalMetaknowledge",
    "PerformanceMetric",
    "PluginError",
    "PluginInfo",
    "PluginRegistry",
    "PluginSpec",
    "PolicyDecision",
    "QualityMetric",
    "RiskGatePolicy",
    "RiskResponsibility",
    "Role",
    "RuleBasedAI",
    "SECIEngine",
    "SafetyMetric",
    "SessionSnapshot",
    "SessionState",
    "SimulatedExpert",
    "SimulationRunner",
    "StepContext",
    "StepOutcome",
    "StepSpec",
    "TaskOutcome",
    "TaskSpec",
    "TraceRecorder",
    "level_for_role",
    "load_plugins",
    "role_for_level",
    "__version__",
]

