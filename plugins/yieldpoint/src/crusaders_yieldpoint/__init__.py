"""yieldpoint bridge for Crusaders.

This package owns the shared handover-policy JSON format, a dependency-free
validator, a declarative policy for the Crusaders core, conversion helpers for
yieldpoint's TypeScript engine, and a cross-implementation conformance fixture.

Importing the package performs no IO.
"""

from __future__ import annotations

from .loader import PolicyBundle, apply_moderators, load_policy, loads
from .plugin import plugin_spec
from .policy import DeclarativeHandoverPolicy
from .rules import Match, evaluate_rules
from .translate import from_yieldpoint, to_yieldpoint
from .validate import (
    ALLOWED_LEVELS,
    ALLOWED_TRIGGERS,
    PolicySchemaError,
    validate_policy,
)

__version__ = "0.1.0"

__all__ = [
    "ALLOWED_LEVELS",
    "ALLOWED_TRIGGERS",
    "DeclarativeHandoverPolicy",
    "Match",
    "PolicyBundle",
    "PolicySchemaError",
    "apply_moderators",
    "evaluate_rules",
    "from_yieldpoint",
    "load_policy",
    "loads",
    "plugin_spec",
    "to_yieldpoint",
    "validate_policy",
    "__version__",
]
