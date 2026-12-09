import csv
import json
import subprocess
import sys
from pathlib import Path


LAB = Path(__file__).resolve().parents[1] / "demos/smart_clinic/policy_lab.py"


def test_policy_lab_pairs_workloads_and_exports_reproducible_replays(tmp_path):
    command = [
        sys.executable, str(LAB), "--seeds", "7", "11", "--initial-fatigue", "0.75",
        "--expert-accuracy", "0.8", "--complexity-shift", "0.1",
        "--output-dir", str(tmp_path),
    ]
    subprocess.run(command, check=True)
    path = tmp_path / "lab.json"
    original = path.read_bytes()
    subprocess.run(command, check=True)
    assert path.read_bytes() == original

    data = json.loads(original)
    samples = []
    confidence_steps = []
    for run in data["replications"]:
        workloads = [
            [(case["task"], [step["complexity"] for step in case["steps"]])
             for case in result["replay"]]
            for result in run["policies"].values()
        ]
        assert all(workload == workloads[0] for workload in workloads)
        samples.append(workloads[0])
        confidence = run["policies"]["confidence-driven"]
        confidence_steps.extend(step for case in confidence["replay"] for step in case["steps"])
        assert confidence["scores"]["handovers"] == sum(
            len(step["handovers"]) for case in confidence["replay"] for step in case["steps"]
        )

    assert samples[0] != samples[1]
    assert {step["controller"] for step in confidence_steps} == {"ai", "expert"}
    assert all(event["reason"] for step in confidence_steps for event in step["handovers"])
    with (tmp_path / "lab.csv").open(newline="") as output:
        rows = list(csv.DictReader(output))
    assert len(rows) == len(data["summary"])
    for row in rows:
        assert row["n_seeds"] == "2"
        assert float(row["ci95_lower"]) <= float(row["ci95_upper"])
        if row["policy"] == "ai-only":
            assert float(row["ci95_lower"]) == float(row["ci95_upper"]) == 0


def test_policy_lab_rejects_duplicate_seeds(tmp_path):
    result = subprocess.run(
        [sys.executable, str(LAB), "--seeds", "7", "7", "--output-dir", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "distinct" in result.stderr
    assert not list(tmp_path.iterdir())
