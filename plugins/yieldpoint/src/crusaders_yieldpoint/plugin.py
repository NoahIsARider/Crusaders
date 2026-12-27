"""Plugin entry point for ``crusaders-yieldpoint``."""

from __future__ import annotations

from crusaders import PluginSpec

from .policy import DeclarativeHandoverPolicy

__all__ = ["plugin_spec"]


def plugin_spec() -> PluginSpec:
    """Return the plugin declaration consumed by ``load_plugins``."""
    return PluginSpec(
        name="yieldpoint",
        version="0.1.0",
        description="Shared declarative handover policies for Crusaders and yieldpoint.",
        provides={"policy": {"declarative": DeclarativeHandoverPolicy}},
    )
