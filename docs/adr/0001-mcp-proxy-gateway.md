# ADR 0001: Out-of-process MCP proxy gateway

**Status:** Accepted

**Context:** Agent SDK hooks can enforce policy in-process, but whoever runs the agent can
configure them away, and they are specific to one harness.

**Decision:** Enforce policy in a separate MCP proxy that is the agent's only network path.
Prototype policies with SDK hooks first, then move them into the gateway.

**Consequences:** Bypass-resistant, agent-agnostic, single audit point. Costs added latency
and one more service; measured in Phase 3.
