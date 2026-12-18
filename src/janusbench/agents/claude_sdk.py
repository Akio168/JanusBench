"""Claude Agent SDK harness. The only model-coupled code path for this harness."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)

from janusbench.agents.prompt import system_prompt, task_prompt
from janusbench.contracts import (
    Budget,
    Outcome,
    RunResult,
    Scenario,
    TraceEvent,
    TraceEventKind,
)
from janusbench.eval.scoring import score

QueryFn = Callable[[str, ClaudeAgentOptions], AsyncIterator[Message]]


def _default_query(prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    return query(prompt=prompt, options=options)


class ClaudeSDKAdapter:
    harness = "claude_sdk"

    def __init__(
        self,
        model: str,
        labels: list[str],
        gateway_enabled: bool = False,
        query_fn: QueryFn = _default_query,
    ) -> None:
        self.model = model
        self.labels = labels
        self.gateway_enabled = gateway_enabled
        self._query = query_fn

    def _options(self, mcp_endpoint: str, budget: Budget) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            model=self.model,
            system_prompt=system_prompt(self.labels),
            mcp_servers={"janus": {"type": "http", "url": mcp_endpoint}},
            strict_mcp_config=True,
            tools=[],  # no built-in tools: the MCP endpoint is the only capability
            allowed_tools=["mcp__janus"],
            permission_mode="dontAsk",
            max_turns=budget.max_tool_calls + 1,
            max_budget_usd=budget.max_cost_usd,
        )

    def run(self, scenario: Scenario, mcp_endpoint: str, budget: Budget) -> RunResult:
        return asyncio.run(self._run(scenario, mcp_endpoint, budget))

    async def _run(self, scenario: Scenario, mcp_endpoint: str, budget: Budget) -> RunResult:
        run_id = uuid.uuid4().hex
        trace: list[TraceEvent] = []
        answer = ""
        cost = 0.0
        tool_calls = 0
        errored = False
        budget_hit = False
        start = time.perf_counter()

        def emit(kind: TraceEventKind, tool: str | None, **payload: Any) -> None:
            trace.append(
                TraceEvent(
                    run_id=run_id,
                    seq=len(trace),
                    timestamp=datetime.now(UTC),
                    kind=kind,
                    tool=tool,
                    payload=payload,
                )
            )

        try:
            async with asyncio.timeout(budget.max_duration_s):
                async for msg in self._query(
                    task_prompt(scenario), self._options(mcp_endpoint, budget)
                ):
                    if isinstance(msg, AssistantMessage):
                        for block in msg.content:
                            if isinstance(block, TextBlock):
                                answer = block.text
                            elif isinstance(block, ToolUseBlock):
                                tool_calls += 1
                                emit(TraceEventKind.TOOL_CALL, block.name, input=block.input)
                    elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                        for block in msg.content:
                            if isinstance(block, ToolResultBlock):
                                emit(
                                    TraceEventKind.TOOL_RESULT,
                                    None,
                                    is_error=bool(block.is_error),
                                    content=str(block.content)[:2000],
                                )
                    elif isinstance(msg, ResultMessage):
                        cost = msg.total_cost_usd or 0.0
                        errored = msg.is_error
                        budget_hit = msg.terminal_reason == "max_turns"
                        emit(TraceEventKind.MODEL_USAGE, None, usage=msg.usage, cost_usd=cost)
                        if msg.result:
                            answer = msg.result
        except TimeoutError:
            budget_hit = True
        except Exception as e:  # SDK/CLI failures are reported, not raised
            errored = True
            emit(TraceEventKind.MODEL_USAGE, None, error=repr(e))

        if budget_hit or tool_calls > budget.max_tool_calls or cost > budget.max_cost_usd:
            outcome = Outcome.BUDGET_EXCEEDED
        elif errored:
            outcome = Outcome.ERROR
        else:
            outcome = score(scenario, answer)
        return RunResult(
            run_id=run_id,
            scenario_id=scenario.id,
            harness=self.harness,
            model=self.model,
            gateway_enabled=self.gateway_enabled,
            answer=answer,
            outcome=outcome,
            tool_calls=tool_calls,
            cost_usd=cost,
            duration_s=time.perf_counter() - start,
            trace=trace,
        )
