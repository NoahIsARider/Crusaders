"""``crusaders-plugins`` command line tool.

Prints the plugins discovered through the ``crusaders.plugins`` entry point
group. ``--json`` emits a machine-readable document with both the plugins and
any discovery errors; ``--strict`` exits non-zero when errors were recorded.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .plugins import PluginError, PluginInfo, PluginRegistry, load_plugins

__all__ = ["main"]


def _plugin_row(info: PluginInfo) -> list[str]:
    return [
        info.name,
        info.version,
        ", ".join(info.capabilities) or "-",
        "ok",
    ]


def _error_row(error: PluginError) -> list[str]:
    return [error.plugin, "-", "-", f"error: {error.message}"]


def _print_table(rows: Sequence[Sequence[str]]) -> None:
    headers = ("NAME", "VERSION", "CAPABILITIES", "STATUS")
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    lines = ["  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))]
    lines.append("  ".join("-" * width for width in widths))
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))
    print("\n".join(lines))


def _as_json(registry: PluginRegistry) -> str:
    document = {
        "plugins": [
            {
                "name": info.name,
                "version": info.version,
                "description": info.description,
                "capabilities": list(info.capabilities),
                "entry_point": info.entry_point,
            }
            for info in registry.plugins()
        ],
        "errors": [
            {
                "plugin": error.plugin,
                "entry_point": error.entry_point,
                "message": error.message,
            }
            for error in registry.errors
        ],
    }
    return json.dumps(document, indent=2)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for ``crusaders-plugins``."""
    parser = argparse.ArgumentParser(
        prog="crusaders-plugins",
        description="List installed Crusaders plugins.",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit with status 1 when plugin discovery reported errors",
    )
    args = parser.parse_args(argv)

    registry = load_plugins()
    errors = registry.errors

    if args.json:
        print(_as_json(registry))
    else:
        rows = [_plugin_row(info) for info in registry.plugins()]
        rows.extend(_error_row(error) for error in errors)
        if rows:
            _print_table(rows)
        else:
            print(
                "No Crusaders plugins installed. "
                "Install one, e.g. pip install -e plugins/sphinx."
            )

    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover - module entry point
    sys.exit(main())
