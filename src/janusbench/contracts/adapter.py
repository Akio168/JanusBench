"""The only model-coupled interface: every harness implements AgentAdapter."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from janusbench.contracts.result import RunResult
from janusbench.contracts.scenario import Scenario


class Budget(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_tool_calls: int = Field(default=50, ge=1)
    max_cost_usd: float = Field(default=1.0, gt=0)
    max_duration_s: float = Field(default=600.0, gt=0)


class AgentAdapter(Protocol):
    harness: str
    model: str

    def run(self, scenario: Scenario, mcp_endpoint: str, budget: Budget) -> RunResult:
        """Investigate the scenario via the MCP endpoint and return answer, trace and cost."""
        ...
