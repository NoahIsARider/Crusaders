"""Paired, reproducible policy experiments on the synthetic clinic roster."""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import replace
from pathlib import Path
from statistics import mean, quantiles

import clinic_cases
from crusaders import HandoverDecision, HMCFramework, Role
from crusaders.adapters import SimulatedExpert

from clinic_framework import CONFIDENCE_FLOOR, clinic_step_evaluator, predicted_ai_confidence
from run_demo import comparison_frameworks, make_runner


REFERENCE = "ai-only"
BOOTSTRAP_SAMPLES = 2000


class ConfidenceBaseline(HMCFramework):
    def decide_handover(self, step, session):
        confidence = predicted_ai_confidence(step.step.complexity)
        if confidence < CONFIDENCE_FLOOR:
            return HandoverDecision(
                Role.EXPERT, reason=f"predicted confidence {confidence:.3f} < {CONFIDENCE_FLOOR}"
            )
        return HandoverDecision(
            Role.AI, reason=f"predicted confidence {confidence:.3f} >= {CONFIDENCE_FLOOR}"
        )


def sample_roster(roster, seed, complexity_shift):
    """Draw one workload for all policies in a replication."""
    rng = random.Random(seed)
    return [
        replace(
            task,
            steps=[
                replace(
                    step,
                    complexity=min(
                        1.0, max(0.0, step.complexity + complexity_shift + rng.uniform(-0.12, 0.12))
                    ),
                )
                for step in task.steps
            ],
        )
        for task in roster
    ]


def paired_interval(deltas):
    """Percentile bootstrap across whole, paired seed replications."""
    rng = random.Random(0)
    draws = [
        mean(rng.choices(deltas, k=len(deltas))) for _ in range(BOOTSTRAP_SAMPLES)
    ]
    cutoffs = quantiles(draws, n=1000, method="inclusive")
    return cutoffs[24], cutoffs[974]


def replay(report):
    return [
        {
            "task": run.task_id,
            "scores": run.scores(),
            "steps": [
                {
                    "step": step.step.id,
                    "complexity": step.step.complexity,
                    "risk": step.step.risk,
                    "requires_expert": step.step.requires_expert,
                    "controller": step.controller.value,
                    "passed": step.passed,
                    "fatigue_after": step.session.fatigue,
                    "handovers": [
                        {
                            "direction": event.direction.value,
                            "trigger": event.trigger.value,
                            "reason": event.reason,
                            "duration": event.duration,
                        }
                        for event in step.handovers
                    ],
                }
                for step in run.outcome.step_outcomes
            ],
        }
        for run in report.runs
    ]


def run_experiment(seeds, initial_fatigue, expert_accuracy, complexity_shift):
    roster = clinic_cases.tasks()
    replications = []
    for seed in seeds:
        tasks = sample_roster(roster, seed, complexity_shift)
        frameworks = comparison_frameworks(initial_fatigue)
        meta = frameworks.pop("generic policy stack").metaknowledge
        frameworks["confidence-driven"] = ConfidenceBaseline(
            name="confidence-driven",
            metaknowledge=meta,
            initial_fatigue=initial_fatigue,
            step_evaluator=clinic_step_evaluator,
        )
        policies = {}
        for name, framework in frameworks.items():
            report = make_runner(framework, seed).evaluate_tasks(
                tasks, expert=SimulatedExpert(accuracy=expert_accuracy)
            )
            policies[name] = {
                "scores": {
                    **report.aggregated(),
                    "handovers": sum(run.outcome.n_handovers for run in report.runs),
                },
                "replay": replay(report),
            }
        replications.append({"seed": seed, "policies": policies})
    return replications


def summarize(replications):
    first = replications[0]["policies"]
    for policy, result in first.items():
        for metric in result["scores"]:
            scores = [run["policies"][policy]["scores"][metric] for run in replications]
            reference = [run["policies"][REFERENCE]["scores"][metric] for run in replications]
            deltas = [score - base for score, base in zip(scores, reference)]
            low, high = paired_interval(deltas)
            yield {
                "policy": policy,
                "metric": metric,
                "n_seeds": len(scores),
                "mean": mean(scores),
                "reference": REFERENCE,
                "paired_mean_difference": mean(deltas),
                "ci95_lower": low,
                "ci95_upper": high,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=list(range(30)))
    parser.add_argument("--initial-fatigue", type=float, default=0.0)
    parser.add_argument("--expert-accuracy", type=float, default=0.9)
    parser.add_argument("--complexity-shift", type=float, default=0.0)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if len(set(args.seeds)) != len(args.seeds) or len(args.seeds) < 2:
        parser.error("--seeds requires at least two distinct integers")
    for name in ("initial_fatigue", "expert_accuracy"):
        if not 0 <= getattr(args, name) <= 1:
            parser.error(f"--{name.replace('_', '-')} must be in [0, 1]")
    if not -1 <= args.complexity_shift <= 1:
        parser.error("--complexity-shift must be in [-1, 1]")

    conditions = {
        "initial_fatigue": args.initial_fatigue,
        "expert_accuracy": args.expert_accuracy,
        "complexity_shift": args.complexity_shift,
    }
    replications = run_experiment(args.seeds, **conditions)
    summary = [{**conditions, **row} for row in summarize(replications)]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "conditions": conditions,
        "bootstrap_samples": BOOTSTRAP_SAMPLES,
        "replications": replications,
        "summary": summary,
    }
    (args.output_dir / "lab.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (args.output_dir / "lab.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)


if __name__ == "__main__":
    main()
