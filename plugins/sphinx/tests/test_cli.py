"""Subprocess test for the ``crusaders-sphinx-check`` entry point."""

import subprocess
import sys

from fake_sphinx import FakeSphinx


def test_check_against_live_fake_server():
    with FakeSphinx() as fake:
        completed = subprocess.run(
            [sys.executable, "-m", "crusaders_sphinx", "check", "--base-url", fake.base_url],
            capture_output=True,
            text=True,
            timeout=60,
        )
    assert completed.returncode == 0, completed.stderr
    assert '"service": "sphinx"' in completed.stdout
    assert '"status": "ok"' in completed.stdout


def test_check_reports_unreachable_server():
    with FakeSphinx() as fake:
        base_url = fake.base_url
    completed = subprocess.run(
        [sys.executable, "-m", "crusaders_sphinx", "check", "--base-url", base_url],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 1
    assert "not reachable" in completed.stderr
