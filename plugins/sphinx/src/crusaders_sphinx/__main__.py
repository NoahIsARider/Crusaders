"""``crusaders-sphinx-check``: print Sphinx health as JSON."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .client import SphinxClient, SphinxError


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for ``crusaders-sphinx-check`` and ``python -m crusaders_sphinx``.

    Accepts an optional ``check`` subcommand so both
    ``crusaders-sphinx-check --base-url ...`` and
    ``python -m crusaders_sphinx check --base-url ...`` work.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "check":
        args = args[1:]
    parser = argparse.ArgumentParser(
        prog="crusaders-sphinx-check",
        description="Check connectivity to a SphinxGo control plane.",
    )
    parser.add_argument("--base-url", default=None, help="Sphinx base URL")
    parsed = parser.parse_args(args)

    client = SphinxClient(base_url=parsed.base_url)
    try:
        health = client.health()
    except SphinxError as exc:
        print(f"Sphinx is not reachable at {client.base_url}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(health, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover - module entry point
    sys.exit(main())
