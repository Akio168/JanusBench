# Design Doc

## Problem
Frontier agent harnesses can diagnose incidents but lack private context, governance, and
measurement. JanusBench adds those layers and measures them.

## Goals
- Every agent tool call passes through one gateway that enforces policy and records a trace.
- Reproducible evaluation: seeded scenarios, isolated environments, CIs.
- Exp A (harness x model) and Exp B (gateway security) run from one pipeline via config switches.

## Non-goals
Multi-tenancy, auth/SSO, polished UI, chat app, supporting every framework.

## Components
| Component | Responsibility | Contract |
|---|---|---|
| Testbed | Services that break in known ways | `Scenario` |
| MCP servers | Prometheus, Loki, deploys, postmortems | MCP |
| Gateway | Policy, approvals, budgets, injection checks, tracing | `PolicyRule`, `TraceEvent` |
| Agent adapters | One per harness, model set by config | `AgentAdapter`, `RunResult` |
| Eval runner | Fresh env per run, N repeats, scoring, stats | `RunResult` |

## Data flow
Alert -> adapter -> gateway (only network path) -> MCP servers. Gateway emits `TraceEvent`s
to the audit store; the eval runner consumes traces and scenarios to produce `RunResult`s.

## Decisions
See [adr/](adr/). Contracts live in `src/janusbench/contracts/`.
