# CRUSADERS: A Dynamic Human-Machine Collaboration Framework

**Design, run and evaluate Human-Machine Collaboration frameworks — without fighting your infra.**

Crusaders is a Python scaffold for teams that build, measure and iteratively improve
*who does what* between AI systems and human experts. It turns the abstract idea of
"human-machine collaboration" into something you can prototype in an afternoon, run
through a simulation, grade on real metrics, and evolve — all while staying true to
one simple mechanism: **dynamic power handover**.

<img width="1024" height="682" alt="image" src="https://github.com/user-attachments/assets/699aa044-b70a-4dfa-aebc-a6c878ac372e" />



---

## Why another framework?

Most "AI orchestration" tools ask you to wire an LLM into a pipeline. That is not
the hard part. The hard part is *deciding who is in control at every step*, knowing
whether that decision was a good one, and turning the evidence into a better policy
next week.

Crusaders answers three questions explicitly:

1. **Who controls each step?** You define the handover logic (policies or a custom
   subclass). We run the choreography.
2. **Did it work?** We measure the process variables that actually mediate outcomes —
   human fatigue, cognitive load, decision time, handover accuracy — and the outcomes
   themselves: quality, efficiency, safety.
3. **What do we know now?** A built-in SECI feedback loop converts observed
   performance into updated organisational meta-knowledge that moderates the next
   round of collaboration.

It is not a workflow engine, not a chatbot SDK, and not a lock-in. It is a measuring
tape and a workshop for your collaboration design.

## The management science behind it

Crusaders is not an arbitrary design — it operationalises a specific, evidence-
shaped view of human-machine collaboration that comes from three research
lineages:

**1. Learning to Defer (ML / decision science).** "When should the AI decide,
and when should it hand over to a human?" is the central question of
human-AI decision-making. The learning-to-defer literature (Chow 1970;
Madras et al. 2018; Mozannar & Sontag 2020) formalises it as an optimisation
problem — and its own authors name three unsolved gaps in real deployment:
*capacity management* (humans are a finite, expensive resource),
*dynamic environments* (a good handover policy drifts as conditions change),
and *the cost of human predictions* (you cannot trial-run every decision past
a clinician). Crusaders is built around exactly those three gaps: session
budgets and fatigue ceilings for the first, an evolving meta-knowledge for the
second, and a deterministic simulator for the third.

**2. Adaptive automation / function allocation (human factors, 40+ years).**
Sheridan & Verplank's levels of automation (1978) and Parasuraman's adaptive
function allocation (1993) established that *static* automation breeds
complacency and out-of-the-loop degradation, while *dynamic* allocation that
responds to workload and risk keeps the human sharp. Kaber & Endsley (2004)
confirmed the performance cost of getting the allocation wrong. Crusaders makes
that 40-year-old finding executable in the LLM era: handover is a first-class
policy object, not an afterthought interrupt.

**3. Organisational knowledge creation (management).** The SECI loop is
Nonaka's model of how organisations learn — socialise, externalise, combine,
internalise. In Crusaders it is the feedback path that converts observed
performance into updated meta-knowledge (AI boundary, expert session limits,
handover cost budget) for the next round. The same code bound to different
meta-knowledge behaves like a different collaboration culture: organisational
AI-governance policy becomes something you can simulate, diff and version.

**Why this matters.** Most "human-in-the-loop" tooling treats the human as a
stop button. Crusaders treats the human as a measured resource and the handover
policy as a tunable instrument: two frameworks can reach the same quality while
one quietly burns out the humans. That difference is the whole point of the
project — and it is the difference organisations actually feel.

## What's inside

| Layer | Pieces | You control |
|---|---|---|
| **Meta-knowledge** | `OrganizationalMetaknowledge`, risk-responsibility bands | The moderator: AI boundary, expert capability, handover timing |
| **Framework** | `HMCFramework` base + `HandoverDecision` | Your dynamic power handover logic |
| **Policies** | Risk gate, confidence, load-aware, composite, always-AI/expert | Reusable handover rules, moderated by meta-knowledge |
| **Actors** | `RuleBasedAI`, `SimulatedExpert`, `OpenAIAdapter` | Drop in a real LLM or a live human client |
| **Mediators** | Fatigue, cognitive load, decision time, handover accuracy | Add your own process variables |
| **Performance** | Quality, efficiency, safety | Add your own DVs |
| **Feedback** | `SECIEngine` (socialise / externalise / combine / internalise) | Tune the learning rate, add your own rules |
| **Observability** | Trace recorder, JSON + Markdown reports | Export to your own pipelines |

## Quick start

```bash
pip install aicrusaders
```

Run a full scenario end-to-end:

```python
from crusaders import SimulationRunner, SECIEngine
from crusaders.scenarios import healthcare_triage

report = SimulationRunner(healthcare_triage.framework(), seed=3).evaluate_tasks(
    healthcare_triage.tasks()
)
print(report.to_markdown())

update = SECIEngine(healthcare_triage.default_metaknowledge()).run(report)
updated = update.apply(healthcare_triage.default_metaknowledge())
print("new AI boundary:", updated.ai_boundary)
```

Or grab a ready-made demo with the CLI:

```bash
crusaders-demo
```

## Visual Studio (GUI)

A frosted-glass web studio for configuring and running frameworks without
writing code — build task flows by drag & drop, compose handover policies,
tune the organisation meta-knowledge, then run the simulation and read the
evaluation report plus SECI feedback.

| | |
|---|---|
| ![Studio main](gui/screenshots/studio-main.png) | ![Preset loaded](gui/screenshots/studio-preset-loaded.png) |
| ![Simulation results](gui/screenshots/studio-results.png) | |

*Top: the studio canvas. Middle: a built-in scenario loaded into the flow.
Bottom: the evaluation report after a run.*

```bash
pip install fastapi uvicorn
cd gui && npm install
./start.sh            # backend on :8000, frontend on :5173 (proxies /api)
```

Open http://localhost:5173. Load a built-in scenario (triage, underwriting,
code review) or assemble your own from the palette on the left; edit any
object's properties in the right-hand inspector; hit **运行模拟** to evaluate.

## Design your own framework in 4 moves

### 1. Describe the work

```python
from crusaders import StepSpec, TaskSpec

task = (
    TaskSpec("loan-1", "Auto loan underwriting")
    .add_step(StepSpec("extract", "Extract applicant data", complexity=0.3, risk=0.2))
    .add_step(StepSpec("approve", "Decision memo", complexity=0.7, risk=0.8))
)
```

### 2. Pick a framework — compose or subclass

The fastest path: compose built-in policies into a plain `HMCFramework`:

```python
from crusaders import HMCFramework
from crusaders.policies import CompositePolicy, ConfidencePolicy, RiskGatePolicy

framework = HMCFramework(
    name="my-review-framework",
    policies=[
        CompositePolicy([
            RiskGatePolicy(base_threshold=0.5),
            ConfidencePolicy(floor=0.4),
        ])
    ],
)
```

The most expressive path: subclass and write the handover rule yourself.

```python
from crusaders import HMCFramework, HandoverDecision, Role

class MyFramework(HMCFramework):
    def decide_handover(self, step, session):
        # your own logic: risk, fatigue, confidence, anything
        if step.step.risk > 0.6 and session.current_controller is Role.AI:
            return HandoverDecision(Role.EXPERT, reason="high risk")
        return HandoverDecision(session.current_controller)
```

### 3. Grade it

```python
report = SimulationRunner(framework, seed=7).evaluate_repeated(task, n_runs=20)
report.to_json("loan-report.json")
print(report.to_markdown())
```

### 4. Learn from it

```python
update = SECIEngine(metaknowledge, learning_rate=0.2).run(report)
framework.metaknowledge = update.apply(framework.metaknowledge)  # next round is moderated
```

## Built-in scenarios

Three opinionated, runnable case studies — start from any of them.

| Scenario | Handover philosophy | Highlights |
|---|---|---|
| `healthcare_triage` | Human-in-the-loop safety net | Risk-gated escalation, expert owns red flags |
| `financial_underwriting` | Confidence-driven delegation | Composite policy, expert owns judgement calls |
| `code_review` | Efficiency-driven, load-aware | AI-first, engineers join for critical files |

```bash
python -c "from crusaders.scenarios import code_review; print(code_review.framework().name)"
```

## Demos

Longer, end-to-end case studies built on the framework — run them, read the
reports, then re-calibrate and watch the handover policy adapt.

| Demo | Question it answers |
|---|---|
| [`demos/smart_clinic/`](demos/smart_clinic/) | When does an AI front-desk diagnose on its own, and when does the doctor take over? A community clinic with an 11-patient roster, a 5-rule handover policy, a SECI learning loop and a 4-framework comparison. |

**smart_clinic results** (11 patients, same roster & seed, 4 handover designs; full report in
[`demos/smart_clinic/outputs/`](demos/smart_clinic/outputs/)):

| framework | quality | safety | efficiency | handover_accuracy | ai_autonomy | decision_time (s) |
|---|---|---|---|---|---|---|
| **adaptive (this demo)** | **1.000** | **1.000** | 0.953 | **0.970** | 0.739 | 2.65 |
| doctor-only | 1.000 | 0.520 | 0.968 | 0.333 | 0.000 | 5.77 |
| ai-only | 0.923 | 0.826 | 1.000 | 0.897 | 1.000 | 1.43 |
| generic policy stack | 1.000 | 0.711 | 0.956 | 0.712 | 0.379 | 4.20 |

→ The adaptive framework matches doctor-only quality at AI-level efficiency, and roughly
**doubles safety and handover accuracy** over both pure-human and pure-AI baselines.

```bash
cd demos/smart_clinic
python run_demo.py
```

## Plug in a real LLM (or a real human)

Both sides of the handover are protocols. Swap the rule-based actors for anything:

```python
from crusaders import OpenAIAdapter

ai = OpenAIAdapter()  # reads USER_LLM_API_KEY / USER_LLM_BASE_URL / USER_LLM_MODEL
report = SimulationRunner(framework).evaluate_tasks(tasks, ai=ai)
```

Or implement `AIModel` / `Expert` yourself — a single method, `act(step, session)`,
so wiring in your internal model or a live operator UI takes minutes.

## Plugins

The core stays dependency-free; optional integrations ship as plugin
distributions discovered through the `crusaders.plugins` entry-point group.

```bash
crusaders-plugins            # name / version / capabilities / status
pip install -e plugins/sphinx -e plugins/yieldpoint
```

- [NoahIsARider/Crusaders](https://github.com/NoahIsARider/Crusaders) — this core framework.
- [LandslideLab/SphinxGo](https://github.com/LandslideLab/SphinxGo) — approval queue and signed capture chain behind `crusaders-sphinx`.
- [LandslideLab/yieldpoint](https://github.com/LandslideLab/yieldpoint) — declarative handover policies shared by `crusaders-yieldpoint`.

See [docs/plugins.md](docs/plugins.md) for the entry-point contract and a
plug-in walkthrough.

## Why the metrics look the way they do

Every framework run produces an `EvaluationReport` with two metric families:

- **Mediators (process)** — *fatigue*, *cognitive load*, *decision time*,
  *handover accuracy*. These are the variables your handover design actually moves.
- **Performance (outcomes)** — *quality* (pass rate), *efficiency*
  (time vs ideal, including handover overhead), *safety* (risk-weighted
  accountability). These are what your organisation ultimately cares about.

The SECI engine reads both, distils lessons, and patches the meta-knowledge
(AI boundary, expert session limits, handover cost budget) so the next run of your
framework is moderated by what actually happened. See `docs/theory.md` for the
details and the notation.

## Formal model of the handover protocol

The runtime measures whether a handover policy is good. [`formal/`](formal/README.md)
proves what the protocol must never do. `formal/PowerHandover.tla` is a TLA⁺
specification of dynamic power handover — every agent holds either *execution*
authority or *authorisation* authority — and TLC model-checks three safety
properties exhaustively:

| property | meaning |
| --- | --- |
| `SeparationOfPowers` | no agent both executes and authorises |
| `AuthorityBudget` | total delegated authority stays within a cap |
| `HumanRetainsAuthorization` | at least one human keeps the grant role |

The specification ships with three deliberately-relaxed configurations, each of
which must produce a counterexample, so a clean run means something:

```bash
cd formal && ./run.sh      # needs java 11+
```

```
safe protocol (all guards in place)
  PASS  PowerHandover.cfg - no invariant violated
  PASS  PowerHandoverBuggy_separation.cfg - SeparationOfPowers violated, as designed
  PASS  PowerHandoverBuggy_human.cfg - HumanRetainsAuthorization violated, as designed
  PASS  PowerHandoverBuggy_budget.cfg - AuthorityBudget violated, as designed
```

## Development

```bash
git clone https://github.com/NoahIsARider/Crusaders.git
cd crusaders
pip install -e ".[dev]"
pytest
```

Everything is deterministic given a seed, so your experiments are reproducible.

We are actively looking for collaborators — known limitations, the roadmap and
how to contribute live in [CONTRIBUTING.md](CONTRIBUTING.md).

## Roadmap

- [ ] Live human-in-the-loop driver (wait-for-operator expert adapter)
- [ ] Chart exports for mediator time-series
- [ ] A/B comparison runner for framework variants
- [ ] Statistical significance helpers for repeated runs

## License

Apache-2.0. Go build something that works better for the humans on the loop.

### Run a factorial policy experiment

```sh
crusaders-experiment demos/experiments/factorial.json --out /tmp/crusaders-study
```

The CLI evaluates every combination of scenario, policy, seed, starting fatigue,
expert accuracy and complexity shift. Each seed generates the same workload
for competing policies. The output directory contains a SQLite checkpoint,
a cell-level CSV and JSON reports with per-task scores and handover reasons.
Rerun the command with the same configuration to resume. Use
`--max-new-cells N` to process a bounded segment.
