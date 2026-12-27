"""Run a scenario against a live SphinxGo instance and print a report.

Start SphinxGo first::

    cd SphinxGo && go run ./cmd/sphinx

Then::

    python plugins/sphinx/examples/run_with_sphinx.py --base-url http://127.0.0.1:8001

Every expert step becomes a Sphinx approval request, so a human (or the
SphinxGo UI/API) must approve or reject each one.
"""

from __future__ import annotations

import argparse

from crusaders import SimulationRunner
from crusaders.scenarios import healthcare_triage
from crusaders_sphinx import (
    HumanReviewLatencyMediator,
    ReviewerAgreementMediator,
    SphinxClient,
    SphinxExpert,
    SphinxObserver,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=None, help="Sphinx base URL")
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=300.0,
        help="seconds to wait for each approval",
    )
    args = parser.parse_args()

    client = SphinxClient(base_url=args.base_url)
    observer = SphinxObserver(client=client)
    framework = healthcare_triage.framework().add_observer(observer)
    expert = SphinxExpert(client=client, wait_timeout_s=args.wait_timeout)

    runner = SimulationRunner(
        framework,
        mediators=[HumanReviewLatencyMediator(), ReviewerAgreementMediator()],
    )
    report = runner.evaluate_tasks(healthcare_triage.tasks(), expert=expert)

    for run in report.runs:
        observer.record_outcome(run.outcome)
    observer.flush()
    chain = observer.verify()

    print(report.to_markdown())
    print()
    print(f"capture events sent: {observer.sent}")
    print(f"capture chain valid: {chain.get('valid')} (checked {chain.get('checked')})")
    return 0 if chain.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
