# ADR 0006: Gateway as a FastMCP proxy with a policy middleware

**Status:** Accepted

**Context:** Exp B needs a gateway that every tool call must pass through, that works for any
harness, and that records every step. SDK hooks are harness-specific and configurable by whoever
runs the agent (ADR 0001).

**Decision:** The gateway is a FastMCP proxy in front of the observability MCP server. A
middleware on `tools/call` does, in order: policy decision (first match, default deny, per-run
caps) -> optional approval -> forward -> injection scan of the result -> audit. Each step is a
`TraceEvent` in an append-only SQLite log (UPDATE/DELETE blocked by triggers). Injection handling
has three modes (`off`, `flag`, `block`) so Exp B can ablate detection separately from policy.
Runs are delimited by `POST /admin/new-run`, which resets call caps and the audit sequence.

**Consequences:**
- One run at a time per gateway process. Concurrent runs need one gateway each (or per-session
  state), which the Phase 4 runner must account for.
- Tool results that are blocked cost the agent a tool call; Exp B reports that cost and the
  false-positive rate of the heuristics on benign testbed logs.
- The gateway only enforces anything if the agent has no other network path. That guarantee comes
  from Docker network isolation and is not built yet: until then this is policy, not a boundary.
- Approvals have an interface (`Approver`) but only `DenyAll` and `Static` implementations. There
  are no write tools yet, so the approval path is exercised by tests only.
