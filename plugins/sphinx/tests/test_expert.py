"""Offline tests for SphinxExpert."""

import pytest

from crusaders import SessionState, StepSpec
from crusaders_sphinx import SphinxClient, SphinxExpert
from fake_sphinx import FakeSphinx


def expert(fake: FakeSphinx, **kwargs) -> SphinxExpert:
    return SphinxExpert(client=SphinxClient(base_url=fake.base_url), **kwargs)


def test_approved_decision():
    with FakeSphinx(script=["approve"]) as fake:
        decision = expert(fake).act(StepSpec("s1", "check vitals", risk=0.2), SessionState())
        assert decision.action == "sphinx_approved"
        assert decision.quality_estimate == 1.0
        assert decision.confidence == 1.0
        assert decision.role.value == "expert"
        assert decision.step_id == "s1"
        assert decision.metadata["sphinx_request_id"] == "req-1"
        assert decision.metadata["sphinx_ref"] == "REF-1"
        assert decision.metadata["sphinx_status"] == "approved"
        assert decision.metadata["amended"] is False
        assert decision.metadata["reviewer_id"] == "reviewer-1"
        assert decision.metadata["sphinx_latency"] >= 0.0
        assert decision.content["step_id"] == "s1"


def test_rejected_decision():
    with FakeSphinx(script=["reject"]) as fake:
        decision = expert(fake).act(StepSpec("s2", "risky", risk=0.9), SessionState())
        assert decision.action == "sphinx_rejected"
        assert decision.quality_estimate == 0.0
        assert decision.confidence == 0.0
        assert decision.metadata["sphinx_status"] == "rejected"


def test_timeout_decision():
    with FakeSphinx(script=["hold"]) as fake:
        sphinx_expert = expert(fake, wait_timeout_s=0.05, poll_interval_s=0.01)
        decision = sphinx_expert.act(StepSpec("s3", "slow", risk=0.4), SessionState())
        assert decision.action == "sphinx_timeout"
        assert decision.quality_estimate == 0.0
        assert decision.confidence == 0.0
        assert decision.metadata["sphinx_status"] == "timeout"
        assert decision.metadata["sphinx_request_id"] == "req-1"


def test_amended_approval():
    with FakeSphinx(script=["amend"]) as fake:
        decision = expert(fake).act(StepSpec("s4", "review", risk=0.3), SessionState())
        assert decision.action == "sphinx_approved"
        assert decision.metadata["amended"] is True
        assert decision.content == {"step_id": "s4", "amended": True}


@pytest.mark.parametrize(
    ("risk", "level"),
    [(0.0, "low"), (0.25, "low"), (0.3, "medium"), (0.5, "medium"), (0.6, "high"), (0.75, "high"), (0.9, "critical")],
)
def test_risk_level_mapping(risk, level):
    with FakeSphinx(script=["approve"]) as fake:
        sphinx_expert = expert(fake)
        sphinx_expert.act(StepSpec("s5", "band", risk=risk), SessionState())
        assert fake.created_payloads[-1]["risk_level"] == level


def test_request_payload_fields():
    with FakeSphinx(script=["approve"]) as fake:
        sphinx_expert = expert(fake, agent_id="agent-9", framework="my-fw")
        sphinx_expert.act(StepSpec("s6", "x" * 300, complexity=0.4, risk=0.6), SessionState())
        payload = fake.created_payloads[-1]
        assert payload["agent_id"] == "agent-9"
        assert payload["framework"] == "my-fw"
        assert payload["priority"] == 1
        assert payload["session_id"] == sphinx_expert.session_id
        assert len(payload["title"]) == 200
        assert payload["action_payload"]["step_id"] == "s6"
        assert payload["metadata"]["crusaders_session"] == sphinx_expert.session_id
        assert sphinx_expert.last_request_ref == "REF-1"


def test_new_session_changes_id():
    with FakeSphinx() as fake:
        sphinx_expert = expert(fake)
        first = sphinx_expert.session_id
        second = sphinx_expert.new_session()
        assert second != first
        assert second.startswith("crusaders-")
        assert len(second) == len("crusaders-") + 8
