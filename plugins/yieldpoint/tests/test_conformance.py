"""Conformance replay against fixture produced by the real yieldpoint engine."""

import json
from pathlib import Path

import pytest

from crusaders_yieldpoint import evaluate_rules

CONFORMANCE = Path(__file__).resolve().parents[1] / "conformance"
POLICY_PATH = CONFORMANCE / "policies" / "adaptive.json"
TRACE_DIR = CONFORMANCE / "traces"


def _traces() -> list[Path]:
    return sorted(TRACE_DIR.glob("*.json"))


def test_fixtures_exist():
    assert POLICY_PATH.is_file()
    assert len(_traces()) >= 2


@pytest.mark.parametrize("trace_path", _traces(), ids=lambda path: path.stem)
def test_replay_matches_yieldpoint(trace_path):
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    assert trace["generated_with"] == "yieldpoint 0.2.2"
    assert len(trace["expect"]) == len(trace["steps"])

    current = policy["initialLevel"]
    for index, (step, expected) in enumerate(zip(trace["steps"], trace["expect"])):
        match = evaluate_rules(
            policy,
            current,
            step["signals"],
            step.get("elapsedMs", 0.0),
        )
        if match is not None:
            current = match.to
        assert current == expected, f"{trace_path.name} step {index}"


def test_coverage_of_all_trigger_kinds():
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    matched: set[str] = set()
    transitions = 0
    for trace_path in _traces():
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        current = policy["initialLevel"]
        for step in trace["steps"]:
            match = evaluate_rules(
                policy, current, step["signals"], step.get("elapsedMs", 0.0)
            )
            if match is not None:
                matched.add(match.rule_id)
                if match.to != current:
                    transitions += 1
                current = match.to
    assert {"risk-gate", "confidence-drop", "timeout-escalate", "human-request"} <= matched
    assert transitions >= 8
