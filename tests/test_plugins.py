"""Tests for the plugin contract, discovery and the CLI."""

import json
import subprocess
import sys

import pytest

from crusaders import (
    CAPABILITIES,
    PluginError,
    PluginInfo,
    PluginRegistry,
    PluginSpec,
    load_plugins,
)
from crusaders import plugins_cli


class Widget:
    def __init__(self, value: int = 0) -> None:
        self.value = value


def spec(name: str = "demo", version: str = "0.1.0", provides=None) -> PluginSpec:
    return PluginSpec(name=name, version=version, provides=provides or {})


class FakeEntryPoint:
    """Minimal stand-in for importlib.metadata.EntryPoint."""

    def __init__(self, name, value, target):
        self.name = name
        self.value = value
        self._target = target

    def load(self):
        if isinstance(self._target, BaseException):
            raise self._target
        return self._target


class TestRegistry:
    def test_register_and_create(self):
        registry = PluginRegistry()
        registry.add_plugin(spec(provides={"mediator": {"widget": Widget}}))
        assert registry.has("mediator", "widget")
        assert registry.names("mediator") == ["widget"]
        instance = registry.create("mediator", "widget", value=7)
        assert isinstance(instance, Widget)
        assert instance.value == 7
        [info] = registry.plugins()
        assert isinstance(info, PluginInfo)
        assert info.name == "demo"
        assert info.capabilities == ("mediator",)
        assert registry.errors == []

    def test_all_capabilities_are_available(self):
        registry = PluginRegistry()
        for capability in CAPABILITIES:
            assert registry.names(capability) == []

    def test_get_missing_raises_key_error(self):
        registry = PluginRegistry()
        with pytest.raises(KeyError):
            registry.get("mediator", "nope")

    def test_unknown_capability_raises_value_error(self):
        registry = PluginRegistry()
        with pytest.raises(ValueError):
            registry.add_plugin(spec(provides={"gadget": {"x": Widget}}))
        for call in (
            lambda: registry.has("gadget", "x"),
            lambda: registry.get("gadget", "x"),
            lambda: registry.create("gadget", "x"),
            lambda: registry.names("gadget"),
        ):
            with pytest.raises(ValueError):
                call()

    def test_duplicate_capability_keeps_first_and_records_error(self):
        registry = PluginRegistry()
        registry.add_plugin(spec("first", provides={"mediator": {"widget": Widget}}))

        class Other(Widget):
            pass

        registry.add_plugin(spec("second", provides={"mediator": {"widget": Other}}))
        assert registry.get("mediator", "widget") is Widget
        assert len(registry.errors) == 1
        error = registry.errors[0]
        assert isinstance(error, PluginError)
        assert error.plugin == "second"
        assert "already provided by first" in error.message
        assert [info.name for info in registry.plugins()] == ["first", "second"]

    def test_duplicate_with_override_replaces(self):
        registry = PluginRegistry()
        registry.add_plugin(spec("first", provides={"mediator": {"widget": Widget}}))

        class Other(Widget):
            pass

        registry.add_plugin(spec("second", provides={"mediator": {"widget": Other}}), override=True)
        assert registry.get("mediator", "widget") is Other
        assert registry.errors == []

    def test_duplicate_plugin_name_records_error(self):
        registry = PluginRegistry()
        registry.add_plugin(spec())
        registry.add_plugin(spec(version="9.9.9"))
        assert len(registry.errors) == 1
        assert registry.plugins()[0].version == "0.1.0"


class TestDiscovery:
    def test_loads_specs(self):
        entry_points = [
            FakeEntryPoint("demo", "demo.plugin:plugin_spec", lambda: spec()),
        ]
        registry = load_plugins(entry_points=entry_points)
        assert [info.name for info in registry.plugins()] == ["demo"]
        assert registry.plugins()[0].entry_point == "demo.plugin:plugin_spec"
        assert registry.errors == []

    def test_import_error_does_not_block_other_plugins(self):
        entry_points = [
            FakeEntryPoint("broken", "broken.plugin:plugin_spec", ImportError("boom")),
            FakeEntryPoint("good", "good.plugin:plugin_spec", lambda: spec("good")),
        ]
        registry = load_plugins(entry_points=entry_points)
        assert [info.name for info in registry.plugins()] == ["good"]
        assert len(registry.errors) == 1
        assert registry.errors[0].plugin == "broken"
        assert "ImportError" in registry.errors[0].message

    def test_non_spec_result_is_an_error(self):
        registry = load_plugins(entry_points=[FakeEntryPoint("x", "x:y", lambda: object())])
        assert registry.errors
        assert "expected PluginSpec" in registry.errors[0].message

    def test_strict_reraises(self):
        entry_points = [FakeEntryPoint("broken", "broken:y", ImportError("boom"))]
        with pytest.raises(ImportError):
            load_plugins(entry_points=entry_points, strict=True)

    def test_core_import_does_not_discover_plugins(self):
        code = (
            "import importlib.metadata\n"
            "def _boom(*args, **kwargs):\n"
            "    raise SystemExit('entry points were read at import time')\n"
            "importlib.metadata.entry_points = _boom\n"
            "import crusaders\n"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
        )
        assert completed.returncode == 0, completed.stderr


class TestCli:
    def test_empty_registry_prints_hint(self, monkeypatch, capsys):
        monkeypatch.setattr(plugins_cli, "load_plugins", lambda: PluginRegistry())
        assert plugins_cli.main([]) == 0
        output = capsys.readouterr().out
        assert "No Crusaders plugins installed" in output

    def test_table_lists_plugins(self, monkeypatch, capsys):
        registry = PluginRegistry()
        registry.add_plugin(spec("demo", provides={"mediator": {"widget": Widget}}))
        monkeypatch.setattr(plugins_cli, "load_plugins", lambda: registry)
        assert plugins_cli.main([]) == 0
        output = capsys.readouterr().out
        assert "NAME" in output and "STATUS" in output
        assert "demo" in output and "ok" in output and "mediator" in output

    def test_json_shape(self, monkeypatch, capsys):
        registry = PluginRegistry()
        registry.add_plugin(spec("demo", provides={"mediator": {"widget": Widget}}))
        monkeypatch.setattr(plugins_cli, "load_plugins", lambda: registry)
        assert plugins_cli.main(["--json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert set(document) == {"plugins", "errors"}
        assert document["plugins"][0]["name"] == "demo"
        assert document["plugins"][0]["capabilities"] == ["mediator"]
        assert document["errors"] == []

    def test_strict_exits_one_on_errors(self, monkeypatch, capsys):
        registry = PluginRegistry()
        registry.add_plugin(spec("first", provides={"mediator": {"widget": Widget}}))
        registry.add_plugin(spec("second", provides={"mediator": {"widget": Widget}}))
        monkeypatch.setattr(plugins_cli, "load_plugins", lambda: registry)
        assert plugins_cli.main(["--strict"]) == 1
        assert "error" in capsys.readouterr().out

    def test_json_reports_errors(self, monkeypatch, capsys):
        registry = PluginRegistry()
        registry.add_plugin(spec("first", provides={"mediator": {"widget": Widget}}))
        registry.add_plugin(spec("second", provides={"mediator": {"widget": Widget}}))
        monkeypatch.setattr(plugins_cli, "load_plugins", lambda: registry)
        assert plugins_cli.main(["--json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert len(document["errors"]) == 1
        assert document["errors"][0]["plugin"] == "second"
