"""Gateway policy rules. First matching rule wins; default is deny."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class PolicyAction(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class PolicyRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    description: str = ""
    tool_pattern: str = Field(description="fnmatch-style pattern over '<server>.<tool>'.")
    action: PolicyAction
    read_only: bool = Field(default=True, description="Whether matched tools are read-only.")
    max_calls_per_run: int | None = Field(default=None, ge=1)
