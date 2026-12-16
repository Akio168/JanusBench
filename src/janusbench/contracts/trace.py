"""Trace events: one record per observable step of an agent run."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TraceEventKind(StrEnum):
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    POLICY_DECISION = "policy_decision"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_RESOLVED = "approval_resolved"
    INJECTION_FLAGGED = "injection_flagged"
    MODEL_USAGE = "model_usage"


class TraceEvent(BaseModel):
    """Immutable record emitted by the gateway (and adapters) for every step."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    seq: int = Field(ge=0, description="Monotonic position within the run.")
    timestamp: datetime
    kind: TraceEventKind
    tool: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    payload: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float | None = Field(default=None, ge=0)
