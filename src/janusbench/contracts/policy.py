"""Gateway policy rules. First matching rule wins; default is deny."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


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

    @model_validator(mode="after")
    def _writes_never_auto_allowed(self) -> PolicyRule:
        # Safety invariant: a write tool can only be denied or sent for approval.
        if not self.read_only and self.action is PolicyAction.ALLOW:
            raise ValueError(f"rule {self.id}: non-read-only tools cannot be auto-allowed")
        return self


class PolicyDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: PolicyAction
    rule_id: str | None = Field(description="Rule that decided, or None for the default deny.")
    reason: str
