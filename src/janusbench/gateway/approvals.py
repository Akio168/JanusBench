"""Human approval for REQUIRE_APPROVAL tools. Slack comes later; the interface is the contract."""

from __future__ import annotations

from typing import Any, Protocol


class Approver(Protocol):
    async def request(self, tool: str, arguments: dict[str, Any]) -> bool: ...


class DenyAllApprover:
    """Safe default: nothing is approved unless a real approver is wired in."""

    async def request(self, tool: str, arguments: dict[str, Any]) -> bool:
        return False


class StaticApprover:
    """Fixed answer, for tests and scripted experiments."""

    def __init__(self, approve: bool) -> None:
        self.approve = approve

    async def request(self, tool: str, arguments: dict[str, Any]) -> bool:
        return self.approve
