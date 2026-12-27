"""Plugin contract and discovery.

A Crusaders plugin is an ordinary Python distribution that exposes one entry
point in the ``crusaders.plugins`` group. The entry point must resolve to a
zero-argument callable returning a :class:`PluginSpec`; loading it must not
perform IO or read configuration, so importing the core never touches plugin
code.

Capabilities are coarse extension points of the platform. Each capability maps
public names to factories (classes are fine) that accept keyword arguments:

.. code-block:: python

    PluginSpec(
        name="my-plugin",
        version="0.1.0",
        provides={"mediator": {"my_metric": MyMediator}},
    )

Register the spec from ``my_plugin/plugin.py``::

    def plugin_spec() -> PluginSpec:
        return PluginSpec(name="my-plugin", version="0.1.0", provides={...})

and declare it in ``pyproject.toml``::

    [project.entry-points."crusaders.plugins"]
    my-plugin = "my_plugin.plugin:plugin_spec"

Failures never abort discovery unless ``strict=True``; they are collected on
:attr:`PluginRegistry.errors`.
"""

from __future__ import annotations

import importlib.metadata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Optional

__all__ = [
    "CAPABILITIES",
    "PluginError",
    "PluginInfo",
    "PluginRegistry",
    "PluginSpec",
    "load_plugins",
]

#: Extension points a plugin may provide.
CAPABILITIES: tuple[str, ...] = (
    "actor.ai",
    "actor.expert",
    "policy",
    "mediator",
    "metric",
    "observer",
    "seci",
    "scenario",
    "metaknowledge",
)

ENTRY_POINT_GROUP = "crusaders.plugins"


@dataclass(frozen=True)
class PluginInfo:
    """Public description of one registered plugin."""

    name: str
    version: str
    description: str
    capabilities: tuple[str, ...]
    entry_point: str


@dataclass(frozen=True)
class PluginSpec:
    """What a plugin declares to the registry.

    ``provides`` is a two-level mapping: capability name -> public name ->
    factory. A factory is any zero-or-more-keyword-argument callable; classes
    are the common case.
    """

    name: str
    version: str
    description: str = ""
    provides: Mapping[str, Mapping[str, Callable[..., Any]]] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginError:
    """A non-fatal problem found while registering or loading a plugin."""

    plugin: str
    entry_point: str
    message: str


class PluginRegistry:
    """In-memory registry of plugin specs and their factories."""

    def __init__(self) -> None:
        self._plugins: dict[str, PluginInfo] = {}
        self._factories: dict[str, dict[str, Callable[..., Any]]] = {
            capability: {} for capability in CAPABILITIES
        }
        self._owners: dict[str, dict[str, str]] = {
            capability: {} for capability in CAPABILITIES
        }
        self._errors: list[PluginError] = []

    # -- registration ----------------------------------------------------------

    def add_plugin(
        self,
        spec: PluginSpec,
        *,
        entry_point: str = "",
        override: bool = False,
    ) -> "PluginRegistry":
        """Register a plugin spec.

        Unknown capability names raise ``ValueError``. A second plugin claiming
        an already-registered capability/name pair is recorded in
        :attr:`errors` and the first registration wins; pass ``override=True``
        to replace it instead.
        """
        self._check_capabilities(spec)
        if spec.name in self._plugins and not override:
            self._errors.append(
                PluginError(spec.name, entry_point, f"plugin {spec.name!r} is already registered")
            )
            return self

        self._plugins[spec.name] = PluginInfo(
            name=spec.name,
            version=spec.version,
            description=spec.description,
            capabilities=tuple(capability for capability in CAPABILITIES if capability in spec.provides),
            entry_point=entry_point,
        )
        for capability, provided in spec.provides.items():
            for public_name, factory in provided.items():
                current = self._factories[capability].get(public_name)
                if current is not None and not override:
                    owner = self._owners[capability].get(public_name, "<unknown>")
                    self._errors.append(
                        PluginError(
                            spec.name,
                            entry_point,
                            f"{capability}:{public_name} already provided by {owner}",
                        )
                    )
                    continue
                self._factories[capability][public_name] = factory
                self._owners[capability][public_name] = spec.name
        return self

    # -- lookup ----------------------------------------------------------------

    def has(self, capability: str, name: str) -> bool:
        return name in self._factories[self._checked(capability)]

    def get(self, capability: str, name: str) -> Callable[..., Any]:
        factories = self._factories[self._checked(capability)]
        try:
            return factories[name]
        except KeyError as exc:
            raise KeyError(f"no plugin provides {capability}:{name}") from exc

    def create(self, capability: str, name: str, **kwargs: Any) -> Any:
        return self.get(capability, name)(**kwargs)

    def names(self, capability: str) -> list[str]:
        return list(self._factories[self._checked(capability)])

    def plugins(self) -> list[PluginInfo]:
        return list(self._plugins.values())

    @property
    def errors(self) -> list[PluginError]:
        return list(self._errors)

    # -- internals -------------------------------------------------------------

    def _checked(self, capability: str) -> str:
        if capability not in self._factories:
            raise ValueError(f"unknown capability: {capability!r}")
        return capability

    def _check_capabilities(self, spec: PluginSpec) -> None:
        for capability in spec.provides:
            if capability not in CAPABILITIES:
                raise ValueError(f"unknown capability: {capability!r}")

    def _record_error(self, error: PluginError) -> None:
        self._errors.append(error)


def load_plugins(
    entry_points: Optional[Iterable[Any]] = None,
    *,
    strict: bool = False,
) -> PluginRegistry:
    """Discover and register plugins from entry points.

    ``entry_points`` may be any iterable of objects exposing ``name``,
    ``value`` and ``load()``. When omitted, the ``crusaders.plugins`` group is
    read through :mod:`importlib.metadata`.

    Each entry point must load to a zero-argument callable returning a
    :class:`PluginSpec`. Every exception is recorded in ``registry.errors`` and
    discovery continues; with ``strict=True`` the first failure is re-raised.
    """
    registry = PluginRegistry()
    if entry_points is None:
        entry_points = importlib.metadata.entry_points(group=ENTRY_POINT_GROUP)
    for entry_point in list(entry_points):
        name = getattr(entry_point, "name", "<unknown>")
        value = getattr(entry_point, "value", "")
        try:
            factory = entry_point.load()
            spec = factory()
            if not isinstance(spec, PluginSpec):
                raise TypeError(
                    f"entry point {name!r} returned {type(spec).__name__}, expected PluginSpec"
                )
            registry.add_plugin(spec, entry_point=value)
        except Exception as exc:  # noqa: BLE001 - discovery must be resilient
            registry._record_error(PluginError(name, value, f"{type(exc).__name__}: {exc}"))
            if strict:
                raise
    return registry
