"""Run and resume factorial handover experiments on built-in scenarios."""

from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
from contextlib import closing
from dataclasses import replace
from itertools import product
from pathlib import Path

from .adapters import SimulatedExpert
from .framework import HMCFramework
from .policies import AlwaysAI, AlwaysExpert, ConfidencePolicy, LoadAwarePolicy, RiskGatePolicy
from .runner import SimulationRunner
from .scenarios import code_review, financial_underwriting, healthcare_triage

SCENARIOS = {
    "code_review": code_review,
    "financial_underwriting": financial_underwriting,
    "healthcare_triage": healthcare_triage,
}
POLICIES = {
    "fixed_ai": lambda: [AlwaysAI()],
    "fixed_expert": lambda: [AlwaysExpert()],
    "adaptive": lambda: [RiskGatePolicy(), LoadAwarePolicy(), ConfidencePolicy()],
}


class ExperimentFramework(HMCFramework):
    def decide_handover(self, step, session):
        step.ai_confidence = max(0.05, 0.95 - 0.6 * step.step.complexity)
        return super().decide_handover(step, session)


def run_cell(scenario_name, policy, seed, fatigue, accuracy, shift):
    scenario = SCENARIOS[scenario_name]
    rng = random.Random(seed)
    tasks = []
    for task in scenario.tasks():
        steps = [
            replace(step, complexity=max(0.0, min(1.0, step.complexity + shift + rng.uniform(-0.12, 0.12))))
            for step in task.steps
        ]
        tasks.append(replace(task, steps=steps))
    framework = ExperimentFramework(
        name=policy, metaknowledge=scenario.default_metaknowledge(),
        policies=POLICIES[policy](), initial_fatigue=fatigue,
    )
    report = SimulationRunner(framework, seed=seed).evaluate_tasks(tasks, expert=SimulatedExpert(accuracy=accuracy))
    result = report.to_dict()
    for row, run in zip(result["runs"], report.runs):
        row["handovers"] = [
            {"step": event.step_id, "direction": event.direction.value,
             "trigger": event.trigger.value, "reason": event.reason}
            for event in run.outcome.events
        ]
    return result


def read_config(path):
    config = json.loads(path.read_bytes())
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    checks = {
        "scenarios": lambda v: isinstance(v, str) and v in SCENARIOS,
        "policies": lambda v: isinstance(v, str) and v in POLICIES,
        "seeds": lambda v: type(v) is int,
        "fatigue": lambda v: type(v) in (int, float) and 0 <= v <= 1,
        "expert_accuracy": lambda v: type(v) in (int, float) and 0 <= v <= 1,
        "complexity_shift": lambda v: type(v) in (int, float) and -1 <= v <= 1,
    }
    factors = {}
    for field, check in checks.items():
        values = config.get(field)
        if not isinstance(values, list) or not values or not all(map(check, values)):
            raise ValueError(f"invalid or empty factor: {field}")
        if len(set(values)) != len(values):
            raise ValueError(f"factor {field} contains duplicate levels")
        factors[field] = values
    return factors


def run_experiment(config_path, output, limit=None):
    factors = read_config(config_path)
    signature = json.dumps({"schema": 1, "factors": factors}, sort_keys=True)
    output.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(output / "checkpoint.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), signature TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS cells (id INTEGER PRIMARY KEY, data TEXT)")
        with db:
            db.execute("INSERT OR IGNORE INTO metadata VALUES (1, ?)", (signature,))
            existing, = db.execute("SELECT signature FROM metadata WHERE id=1").fetchone()
            if existing != signature:
                raise ValueError("checkpoint belongs to a different configuration")
        done = {row[0] for row in db.execute("SELECT id FROM cells")}
        evaluated = 0
        total = 0
        for index, levels in enumerate(product(*factors.values())):
            total += 1
            if index in done or (limit is not None and evaluated >= limit):
                continue
            result = run_cell(*levels)
            data = {"cell": index, "factors": dict(zip(factors, levels)), "result": result}
            with db:
                db.execute("INSERT OR IGNORE INTO cells VALUES (?, ?)", (index, json.dumps(data)))
            evaluated += 1
        rows = [json.loads(row[0]) for row in db.execute("SELECT data FROM cells ORDER BY id")]
    with (output / "summary.csv").open("w", encoding="utf-8", newline="") as file:
        metrics = list(rows[0]["result"]["aggregated"]) if rows else []
        writer = csv.DictWriter(file, fieldnames=["cell", *factors, *metrics])
        writer.writeheader()
        for row in rows:
            writer.writerow({"cell": row["cell"], **row["factors"], **row["result"]["aggregated"]})
    (output / "results.json").write_text(
        json.dumps({"factors": factors, "expected_cells": total, "cells": rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(rows), total


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--max-new-cells", type=int)
    args = parser.parse_args(argv)
    if args.max_new_cells is not None and args.max_new_cells < 1:
        parser.error("--max-new-cells must be positive")
    try:
        done, total = run_experiment(args.config, args.out, args.max_new_cells)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"error: {error}\n")
    print(f"{done}/{total} cells completed -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
