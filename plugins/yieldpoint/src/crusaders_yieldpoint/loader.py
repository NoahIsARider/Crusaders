"""Loading shared policies and applying their moderators."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Union

from crusaders import OrganizationalMetaknowledge

from .validate import PolicySchemaError, validate_policy

__all__ = ["PolicyBundle", "apply_moderators", "load_policy", "loads"]


@dataclass(frozen=True)
class PolicyBundle:
    """A validated policy document plus its optional moderators."""

    policy: Mapping[str, Any]
    moderators: Mapping[str, Any] = field(default_factory=dict)


def loads(text: str) -> PolicyBundle:
    """Parse and validate a policy document from a JSON string."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PolicySchemaError([f"$: invalid JSON ({exc.msg} at position {exc.pos})"]) from exc
    errors = validate_policy(data)
    if errors:
        raise PolicySchemaError(errors)
    policy = dict(data)
    moderators = policy.pop("moderators", None) or {}
    if not isinstance(moderators, Mapping):
        raise PolicySchemaError(["moderators: expected an object"])
    return PolicyBundle(policy=policy, moderators=dict(moderators))


def load_policy(path: Union[str, Path]) -> PolicyBundle:
    """Load and validate a policy document from disk."""
    return loads(Path(path).read_text(encoding="utf-8"))


def apply_moderators(
    metaknowledge: OrganizationalMetaknowledge,
    moderators: Mapping[str, Any],
) -> OrganizationalMetaknowledge:
    """Map policy moderators onto meta-knowledge in a single version bump.

    ``OrganizationalMetaknowledge.update_from`` is the only writer; an empty
    mapping leaves the version untouched.
    """
    patch: dict[str, Any] = {}
    if "ai_boundary_max_complexity" in moderators:
        patch.setdefault("ai_boundary", {})["max_complexity"] = moderators[
            "ai_boundary_max_complexity"
        ]
    if "fatigue_ceiling" in moderators:
        patch.setdefault("handover_timing", {})["fatigue_ceiling"] = moderators["fatigue_ceiling"]
    if "expert_session_limit" in moderators:
        patch.setdefault("expert_capability", {})["max_steps_per_session"] = moderators[
            "expert_session_limit"
        ]
    if "handover_overhead_budget" in moderators:
        patch.setdefault("handover_timing", {})["handover_overhead_budget"] = moderators[
            "handover_overhead_budget"
        ]
    if not patch:
        return metaknowledge
    return metaknowledge.update_from(patch)
