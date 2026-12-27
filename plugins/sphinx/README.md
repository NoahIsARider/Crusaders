# crusaders-sphinx

SphinxGo integration for [Crusaders](https://github.com/NoahIsARider/Crusaders).

SphinxGo ([LandslideLab/SphinxGo](https://github.com/LandslideLab/SphinxGo)) is a
Go control plane that queues agent actions for human approval and records agent
activity in a SHA3-256 + Ed25519 capture chain. This plugin turns that queue into
a Crusaders `Expert`, forwards handover events into the capture chain, and adds
two mediators derived from approval metadata.

## Install

```bash
pip install -e plugins/sphinx
```

The core stays dependency-free; this plugin uses only the Python standard
library.

## Components

| Capability | Name | Class |
| --- | --- | --- |
| `actor.expert` | `sphinx` | `SphinxExpert` |
| `observer` | `sphinx` | `SphinxObserver` |
| `mediator` | `human_review_latency` | `HumanReviewLatencyMediator` |
| `mediator` | `reviewer_agreement` | `ReviewerAgreementMediator` |

`SphinxExpert` maps a step to a Sphinx request (`risk_level` follows the
configurable risk bands) and waits for the reviewer. The resulting
`quality_estimate` is a gate outcome, not a competence estimate: approved
requests score `quality_when_approved` (1.0 by default), rejected requests score
`quality_when_rejected` (0.0), and a wait timeout scores 0.0.

## Use it

```python
from crusaders import HMCFramework, SimulationRunner
from crusaders.scenarios import healthcare_triage
from crusaders_sphinx import SphinxClient, SphinxExpert, SphinxObserver

client = SphinxClient()  # http://127.0.0.1:8001 or $SPHINX_BASE_URL
framework = healthcare_triage.framework().add_observer(SphinxObserver(client=client))
report = SimulationRunner(framework).evaluate_tasks(
    healthcare_triage.tasks(), expert=SphinxExpert(client=client)
)
print(report.to_markdown())
```

Run SphinxGo first:

```bash
cd SphinxGo && go run ./cmd/sphinx
```

Then verify connectivity:

```bash
crusaders-sphinx-check --base-url http://127.0.0.1:8001
```

A full example lives in `examples/run_with_sphinx.py`.

## Capture chain

`SphinxObserver` buffers `state_change` / `handover` events and flushes them to
`POST /api/capture` when the buffer reaches `flush_size` (default 50). Call
`record_outcome(outcome)` after each run to append `tool_call` /
`step_decision` records, then `flush()` and `verify()` to check the chain.
`flush()` raises `SphinxError` if the server acknowledges fewer events than
were sent.
