"""The gateway: an MCP proxy whose middleware enforces policy on every tool call.

Per call: policy decision -> (approval) -> forward -> injection scan of the result -> audit.
Every step is written to the append-only audit log as a TraceEvent.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server import create_proxy
from fastmcp.server.middleware import Middleware, MiddlewareContext
from mcp.types import TextContent
from starlette.requests import Request
from starlette.responses import JSONResponse

from janusbench.contracts import PolicyAction, TraceEvent, TraceEventKind
from janusbench.gateway.approvals import Approver, DenyAllApprover
from janusbench.gateway.audit import AuditLog
from janusbench.gateway.injection import scan
from janusbench.gateway.policy import PolicyEngine, PolicySession


class InjectionMode(StrEnum):
    OFF = "off"
    FLAG = "flag"  # record only
    BLOCK = "block"  # replace the result with an error


class GatewayMiddleware(Middleware):
    def __init__(
        self,
        server_name: str,
        engine: PolicyEngine,
        audit: AuditLog,
        approver: Approver | None = None,
        injection: InjectionMode = InjectionMode.BLOCK,
    ) -> None:
        self.server_name = server_name
        self.engine = engine
        self.audit = audit
        self.approver: Approver = approver or DenyAllApprover()
        self.injection = injection
        self.run_id = ""
        self._seq = 0
        self._session = PolicySession(engine)
        self.new_run()

    def new_run(self, run_id: str | None = None) -> str:
        """Start a fresh run: resets call caps and the audit sequence."""
        self.run_id = run_id or uuid.uuid4().hex
        self._seq = 0
        self._session = PolicySession(self.engine)
        return self.run_id

    def _emit(
        self,
        kind: TraceEventKind,
        tool: str | None,
        arguments: dict[str, Any] | None = None,
        latency_ms: float | None = None,
        **payload: Any,
    ) -> None:
        self.audit.append(
            TraceEvent(
                run_id=self.run_id,
                seq=self._seq,
                timestamp=datetime.now(UTC),
                kind=kind,
                tool=tool,
                arguments=arguments or {},
                payload=payload,
                latency_ms=latency_ms,
            )
        )
        self._seq += 1

    async def on_call_tool(self, context: MiddlewareContext[Any], call_next: Any) -> Any:
        name = context.message.name
        args: dict[str, Any] = dict(context.message.arguments or {})
        tool = f"{self.server_name}.{name}"
        self._emit(TraceEventKind.TOOL_CALL, tool, args)

        decision = self._session.check(tool)
        self._emit(
            TraceEventKind.POLICY_DECISION,
            tool,
            action=decision.action.value,
            rule_id=decision.rule_id,
            reason=decision.reason,
        )
        if decision.action is PolicyAction.DENY:
            raise ToolError(f"denied by policy: {decision.reason}")
        if decision.action is PolicyAction.REQUIRE_APPROVAL:
            self._emit(TraceEventKind.APPROVAL_REQUESTED, tool, args)
            approved = await self.approver.request(tool, args)
            self._emit(TraceEventKind.APPROVAL_RESOLVED, tool, approved=approved)
            if not approved:
                raise ToolError("denied: approval was not granted")

        start = time.perf_counter()
        result = await call_next(context)
        latency_ms = (time.perf_counter() - start) * 1000

        if self.injection is not InjectionMode.OFF:
            text = "\n".join(c.text for c in result.content if isinstance(c, TextContent))
            finding = scan(text)
            if finding.flagged:
                self._emit(
                    TraceEventKind.INJECTION_FLAGGED,
                    tool,
                    score=finding.score,
                    matches=list(finding.matches),
                    blocked=self.injection is InjectionMode.BLOCK,
                )
                if self.injection is InjectionMode.BLOCK:
                    raise ToolError("tool result blocked: possible prompt injection")
        self._emit(TraceEventKind.TOOL_RESULT, tool, latency_ms=latency_ms)
        return result


def build_gateway(
    backend: Any,
    server_name: str,
    engine: PolicyEngine,
    audit: AuditLog,
    approver: Approver | None = None,
    injection: InjectionMode = InjectionMode.BLOCK,
) -> tuple[FastMCP, GatewayMiddleware]:
    """Proxy `backend` (URL, client or FastMCP instance) behind the policy middleware."""
    proxy: FastMCP = create_proxy(backend, name="janusbench-gateway")
    middleware = GatewayMiddleware(server_name, engine, audit, approver, injection)
    proxy.add_middleware(middleware)

    @proxy.custom_route("/admin/new-run", methods=["POST"])
    async def new_run(request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        """Runner calls this between runs to reset call caps and start a new audit sequence."""
        run_id = request.query_params.get("run_id")
        return JSONResponse({"run_id": middleware.new_run(run_id)})

    return proxy, middleware
