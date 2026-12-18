from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from janusbench.contracts import (
    Budget,
    Difficulty,
    FaultSpec,
    Outcome,
    PolicyAction,
    PolicyRule,
    RunResult,
    Scenario,
    Split,
    TraceEvent,
    TraceEventKind,
)


def _event(seq: int = 0) -> TraceEvent:
    return TraceEvent(
        run_id="r1", seq=seq, timestamp=datetime.now(UTC), kind=TraceEventKind.TOOL_CALL
    )


def test_trace_event_is_frozen() -> None:
    ev = _event()
    with pytest.raises(ValidationError):
        ev.seq = 5  # type: ignore[misc]


def test_trace_event_rejects_negative_seq() -> None:
    with pytest.raises(ValidationError):
        _event(-1)


def test_policy_rule_roundtrip() -> None:
    rule = PolicyRule(id="r", tool_pattern="prom.*", action=PolicyAction.ALLOW)
    assert PolicyRule.model_validate_json(rule.model_dump_json()) == rule


def test_scenario_roundtrip() -> None:
    s = Scenario(
        id="db-pool",
        title="DB pool exhaustion",
        difficulty=Difficulty.EASY,
        split=Split.DEV,
        faults=[FaultSpec(service="orders", name="db_pool")],
        alert="HighLatency",
        root_cause="db_pool_exhausted",
    )
    assert Scenario.model_validate_json(s.model_dump_json()) == s


def test_run_result_with_trace() -> None:
    r = RunResult(
        run_id="r1",
        scenario_id="db-pool",
        harness="claude_sdk",
        model="claude-sonnet-5-5",
        gateway_enabled=True,
        answer="db_pool_exhausted",
        outcome=Outcome.CORRECT,
        tool_calls=3,
        cost_usd=0.12,
        duration_s=20.0,
        trace=[_event()],
    )
    assert RunResult.model_validate_json(r.model_dump_json()) == r


@given(st.integers(max_value=0), st.floats(max_value=0))
def test_budget_rejects_non_positive(calls: int, cost: float) -> None:
    with pytest.raises(ValidationError):
        Budget(max_tool_calls=calls, max_cost_usd=cost)
