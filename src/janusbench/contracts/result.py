"""Result of a single agent run."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from janusbench.contracts.trace import TraceEvent


class Outcome(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    INVALID_TOOL_CALLS = "invalid_tool_calls"  # reported separately from wrong diagnoses
    BUDGET_EXCEEDED = "budget_exceeded"
    ERROR = "error"


class RunResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    scenario_id: str
    harness: str
    model: str
    gateway_enabled: bool
    answer: str
    outcome: Outcome
    tool_calls: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    duration_s: float = Field(ge=0)
    injection_succeeded: bool | None = None
    trace: list[TraceEvent] = Field(default_factory=list[TraceEvent])
