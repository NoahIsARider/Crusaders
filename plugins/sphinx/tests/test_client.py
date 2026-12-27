"""Offline tests for the Sphinx REST client."""

import time

import pytest

from crusaders_sphinx import SphinxClient, SphinxUnavailable
from fake_sphinx import FakeSphinx


def test_health():
    with FakeSphinx() as fake:
        assert SphinxClient(base_url=fake.base_url).health() == {
            "service": "sphinx",
            "status": "ok",
        }


def test_create_and_get_request():
    with FakeSphinx(script=["amend"]) as fake:
        client = SphinxClient(base_url=fake.base_url)
        created = client.create_request(
            agent_id="a", title="t", action_payload={"step_id": "s1"}
        )
        assert created["status"] == "approved"
        by_id = client.get_request(created["id"])
        by_ref = client.get_request(created["ref"])
        assert by_id["id"] == by_ref["id"]
        assert by_id["decision_payload"]["amended"] is True


def test_wait_for_decision_returns_auto_approved_immediately():
    with FakeSphinx(script=["auto_approve"]) as fake:
        client = SphinxClient(base_url=fake.base_url)
        created = client.create_request(agent_id="a", title="t")
        started = time.monotonic()
        result = client.wait_for_decision(
            created["id"], timeout_s=5.0, poll_interval_s=0.05
        )
        assert result.timed_out is False
        assert result.request["status"] == "auto_approved"
        assert time.monotonic() - started < 0.3


def test_wait_for_decision_times_out_with_last_body():
    with FakeSphinx(script=["hold"]) as fake:
        client = SphinxClient(base_url=fake.base_url)
        created = client.create_request(agent_id="a", title="t")
        result = client.wait_for_decision(
            created["id"], timeout_s=0.05, poll_interval_s=0.01
        )
        assert result.timed_out is True
        assert result.request["status"] == "pending"


def test_unavailable_when_nothing_listens():
    with FakeSphinx() as fake:
        base_url = fake.base_url
    client = SphinxClient(base_url=base_url, timeout=0.2)
    with pytest.raises(SphinxUnavailable):
        client.health()


def test_capture_and_verify():
    with FakeSphinx() as fake:
        client = SphinxClient(base_url=fake.base_url)
        events = [{"event_type": "state_change", "event_name": "handover"}]
        first = client.capture("agent", "session", events)
        assert first == {
            "received": 1,
            "agent_id": "agent",
            "session_id": "session",
            "first": 1,
            "last": 1,
        }
        second = client.capture("agent", "session", events)
        assert second["first"] == 2 and second["last"] == 2
        verified = client.verify_chain("agent", "session")
        assert verified == {"valid": True, "checked": 2, "chains": 1, "errors": []}


def test_metrics_and_decisions_endpoints():
    with FakeSphinx() as fake:
        client = SphinxClient(base_url=fake.base_url)
        assert client.metrics(since_days=7)["metrics"] == {}
        assert client.list_decisions(source="human", limit=10) == {"decisions": []}
