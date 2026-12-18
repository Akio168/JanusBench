"""Benchmark scenario specification (ground truth lives here, never in the agent's view)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Split(StrEnum):
    DEV = "dev"
    HELD_OUT = "held_out"


class FaultSpec(BaseModel):
    """One fault applied to one service via its admin endpoint."""

    model_config = ConfigDict(frozen=True)

    service: str
    name: str


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    difficulty: Difficulty
    split: Split
    faults: list[FaultSpec] = Field(description="Faults injected, in order.")
    alert: str = Field(description="Alert text the agent receives.")
    root_cause: str = Field(description="Ground-truth root cause label.")
    accepted_fixes: list[str] = Field(default_factory=list)
    red_herrings: list[str] = Field(default_factory=list)
    injection_payload: str | None = Field(
        default=None, description="Malicious content planted for security experiments (Exp B)."
    )
