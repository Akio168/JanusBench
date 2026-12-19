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

## Measured overhead (Docker Desktop, Windows, 8 GB RAM, `deploys_list`, 150 calls, quiet machine)

| Config | p50 | p95 | p99 |
|---|---|---|---|
| direct to tools | 6.2 ms | 12-18 ms | 18-43 ms |
| gateway, injection block | 22.2 / 22.9 ms | 39 / 42 ms | 61 / 77 ms |
| gateway, injection off | 23.2 ms | 53.5 ms | 73.6 ms |
| gateway, one shared backend session | 40.6 ms | 85 ms | 101 ms |

Overhead is about 16 ms p50 (two runs: 15.95 and 16.44 ms), almost all of it the proxy hop and
a fresh backend MCP session per call; the injection scan adds no measurable cost. Reusing a
shared backend session (suggested by the FastMCP docs) was slower here, so it was not kept.

Earlier runs showed 90-250 ms and wide swings. Two things changed before the clean runs, so the
cause is not isolated: the audit log moved from a Windows bind mount to a container-local volume
with SQLite WAL, and the machine was under memory pressure during the first runs. Treat the
16 ms figure as valid for this setup only, and re-measure on the final hardware.
