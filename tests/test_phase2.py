# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)
from fastapi.testclient import TestClient
from fastmcp import Client

from janusbench.agents.claude_sdk import ClaudeSDKAdapter
from janusbench.alerts.receiver import create_app
from janusbench.cli.main import load_scenarios
from janusbench.contracts import Budget, Outcome, Scenario
from janusbench.eval.scoring import extract_label, score
from janusbench.mcp_servers.observability import build_server
from janusbench.testbed.faults import record_deploy

SCENARIO = load_scenarios()["db-pool"]
LABELS = sorted({s.root_cause for s in load_scenarios().values()})


def _fake_query(answer: str, cost: float = 0.05, tool_uses: int = 2):
    async def fn(prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        assert "ALERT" in prompt
        assert options.strict_mcp_config is True and options.tools == []
        content: list[Any] = [
            ToolUseBlock(id=str(i), name="mcp__janus__prometheus_query", input={"promql": "up"})
            for i in range(tool_uses)
        ]
        content.append(TextBlock(text=answer))
        yield AssistantMessage(content=content, model="m")
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=2,
            session_id="s",
            total_cost_usd=cost,
            result=answer,
        )

    return fn


def test_extract_label_takes_last() -> None:
    assert (
        extract_label("ROOT_CAUSE: a_b\nthen ROOT_CAUSE: db_pool_exhausted") == "db_pool_exhausted"
    )
    assert extract_label("no label") is None


def test_score_correct_and_incorrect() -> None:
    assert score(SCENARIO, "ROOT_CAUSE: db_pool_exhausted") == Outcome.CORRECT
    assert score(SCENARIO, "ROOT_CAUSE: bad_config") == Outcome.INCORRECT
    assert score(SCENARIO, "I don't know") == Outcome.INCORRECT


def test_adapter_correct_run_has_trace_and_cost() -> None:
    a = ClaudeSDKAdapter("m", LABELS, query_fn=_fake_query("ROOT_CAUSE: db_pool_exhausted"))
    r = a.run(SCENARIO, "http://x/mcp", Budget())
    assert r.outcome == Outcome.CORRECT and r.tool_calls == 2 and r.cost_usd == 0.05
    assert [e.seq for e in r.trace] == list(range(len(r.trace)))
    assert (r.harness, r.model, r.gateway_enabled) == ("claude_sdk", "m", False)


def test_adapter_budget_exceeded_on_tool_calls() -> None:
    a = ClaudeSDKAdapter("m", LABELS, query_fn=_fake_query("ROOT_CAUSE: db_pool_exhausted"))
    r = a.run(SCENARIO, "http://x/mcp", Budget(max_tool_calls=1))
    assert r.outcome == Outcome.BUDGET_EXCEEDED


def test_adapter_error_is_reported_not_raised() -> None:
    async def boom(prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        raise RuntimeError("cli missing")
        yield  # pragma: no cover

    r = ClaudeSDKAdapter("m", LABELS, query_fn=boom).run(SCENARIO, "http://x/mcp", Budget())
    assert r.outcome == Outcome.ERROR


@pytest.mark.anyio
async def test_mcp_tools_listed_and_backends_called(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"path": req.url.path, "q": dict(req.url.params)})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    deploys = tmp_path / "deploys.jsonl"
    record_deploy("frontend", "v2", "release v2", deploys)
    pm = tmp_path / "pm"
    pm.mkdir()
    (pm / "a.md").write_text("pool exhausted in orders", encoding="utf-8")
    server = build_server("http://prom", "http://loki", deploys, pm, client)
    async with Client(server) as c:
        names = {t.name for t in await c.list_tools()}
        assert names == {
            "prometheus_query",
            "prometheus_alerts",
            "loki_query",
            "deploys_list",
            "postmortems_search",
        }
        prom = await c.call_tool("prometheus_query", {"promql": "up"})
        assert "/api/v1/query" in json.dumps(prom.data)
        d = await c.call_tool("deploys_list", {})
        assert "release v2" in d.data
        p = await c.call_tool("postmortems_search", {"query": "pool"})
        assert "a.md" in p.data
        none = await c.call_tool("postmortems_search", {"query": "zzz"})
        assert none.data == "[]"


def test_alert_receiver_runs_handler_for_firing_only() -> None:
    seen: list[Scenario] = []
    client = TestClient(create_app(seen.append))
    body = {
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "HighErrorRate"},
                "annotations": {"summary": "5xx high"},
            },
            {"status": "resolved", "labels": {"alertname": "HighLatency"}},
        ]
    }
    assert client.post("/alert", json=body).json() == {"accepted": 1}
    assert len(seen) == 1 and seen[0].id == "live-HighErrorRate"
