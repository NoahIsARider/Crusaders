# crusaders-yieldpoint

Shared declarative handover policies between
[Crusaders](https://github.com/NoahIsARider/Crusaders) and
[LandslideLab/yieldpoint](https://github.com/LandslideLab/yieldpoint) (MIT,
`yieldpoint@0.2.2`).

The package owns one JSON format, a dependency-free validator, a Crusaders
policy implementation, translation helpers and a conformance fixture generated
by the real TypeScript engine.

## Install

```bash
pip install -e plugins/yieldpoint
```

Only the standard library is used.

## Policy format

```json
{
  "name": "triage-adaptive",
  "initialLevel": "consultant",
  "rules": [
    { "id": "risk-gate", "from": "any",
      "when": [{ "type": "risk", "above": 0.6 }], "to": "operator", "priority": 10 }
  ],
  "moderators": {
    "ai_boundary_max_complexity": 0.8,
    "fatigue_ceiling": 0.75,
    "expert_session_limit": 6,
    "handover_overhead_budget": 3.0
  }
}
```

Levels (`operator`, `collaborator`, `consultant`, `approver`, `observer`,
`machine-only`) and trigger types (`confidence`, `risk`, `cost`, `timeout`,
`human-request`, `signal`) are aligned with yieldpoint. `custom` triggers are
JavaScript functions and therefore rejected by the validator. Additional
properties are allowed at the top level and inside rules, mirroring
yieldpoint's `validatePolicy`.

## Use it

```python
from crusaders import HMCFramework
from crusaders_yieldpoint import apply_moderators, load_policy, DeclarativeHandoverPolicy

bundle = load_policy("handover-policy.json")
framework = HMCFramework(
    policies=[DeclarativeHandoverPolicy(bundle.policy)],
    metaknowledge=apply_moderators(HMCFramework().metaknowledge, bundle.moderators),
)
```

`apply_moderators` writes through `OrganizationalMetaknowledge.update_from`, so
all keys land in one version bump and an empty mapping leaves the version
untouched.

## Semantics

* Rules are evaluated by `priority` (descending) then declaration order.
* Every trigger in `when` must hold; `below`/`above` are strict.
* `timeout` compares against Crusaders' simulated time (decision latencies plus
  handover overhead), in milliseconds.
* `cost` is proxied by human fatigue, i.e. the cost of pulling a person in.
* Changing the autonomy level without changing the controlling role does not
  emit a handover event; the change is recorded in the policy decision reason.

## Conformance

`conformance/gen.mjs` runs `yieldpoint@0.2.2` over the traces in
`conformance/traces/` and writes the expected level after each step. The Python
test suite replays the same traces through `evaluate_rules` and must match.

```bash
cd conformance && npm install && node gen.mjs
python -m pytest plugins/yieldpoint -q
```
