"""Offline tests for SphinxObserver."""

from crusaders import (
    HandoverDirection,
    HandoverEvent,
    HandoverTrigger,
    HMCFramework,
    StepContext,
    StepSpec,
    TaskSpec,
)
from crusaders_sphinx import SphinxClient, SphinxObserver
from fake_sphinx import FakeSphinx


def event(step_id: str = "s1") -> HandoverEvent:
    return HandoverEvent(
        timestamp=0.0,
        direction=HandoverDirection.AI_TO_EXPERT,
        trigger=HandoverTrigger.POLICY,
        step_id=step_id,
        reason="risk gate",
        duration=0.5,
    )


def context(step_id: str = "s1") -> StepContext:
    task = TaskSpec("t1", "demo")
    return StepContext(task, StepSpec(step_id, "step"), 0)


def test_buffers_and_auto_flushes():
    with FakeSphinx() as fake:
        observer = SphinxObserver(
            client=SphinxClient(base_url=fake.base_url), agent_id="a", session_id="s",
            flush_size=2,
        )
        observer(event("s1"), context("s1"))
        assert observer.buffered == 1 and observer.sent == 0
        observer(event("s2"), context("s2"))
        assert observer.buffered == 0
        assert observer.sent == 2
        assert observer.last_sequence == 2
        events = fake.captured[("a", "s")]
        assert [item["event_name"] for item in events] == ["handover", "handover"]
        assert events[0]["event_type"] == "state_change"
        assert events[0]["input_payload"] == {
            "direction": "ai->expert",
            "trigger": "policy",
            "step_id": "s1",
        }
        assert events[0]["output_payload"] == {"reason": "risk gate", "outcome": "success"}
        assert events[0]["metadata"] == {"framework": "t1", "duration": 0.5, "task_id": "t1"}
        assert events[0]["status"] == "ok"


def test_verify_returns_chain_report():
    with FakeSphinx() as fake:
        observer = SphinxObserver(
            client=SphinxClient(base_url=fake.base_url), agent_id="a", session_id="s"
        )
        observer(event(), context())
        observer.flush()
        report = observer.verify()
        assert report["valid"] is True
        assert report["checked"] == 1
        assert report["errors"] == []


def test_record_outcome_writes_tool_calls():
    task = TaskSpec("t1", "demo").add_step(StepSpec("s1", "first", risk=0.2))
    task.add_step(StepSpec("s2", "second", risk=0.8))
    outcome = HMCFramework().run(task)

    with FakeSphinx() as fake:
        observer = SphinxObserver(
            client=SphinxClient(base_url=fake.base_url), agent_id="a", session_id="s",
            flush_size=100,
        )
        observer.record_outcome(outcome)
        assert observer.buffered == 2
        observer.flush()
        events = fake.captured[("a", "s")]
        assert all(item["event_type"] == "tool_call" for item in events)
        assert events[0]["event_name"] == "step_decision"
        assert set(events[0]["input_payload"]) == {"step_id", "complexity", "risk"}
        assert set(events[0]["output_payload"]) == {
            "controller",
            "action",
            "confidence",
            "quality_estimate",
            "latency",
            "passed",
        }
        assert observer.sent == 2
