<div align="center">

# JanusBench

**A control plane and benchmark for safe, measurable production AI agents.**

[![CI](https://github.com/Akio168/JanusBench/actions/workflows/ci.yml/badge.svg)](https://github.com/Akio168/JanusBench/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-Phase%201%20(in%20progress)-orange)

[Why](#why) · [Architecture](#architecture) · [Experiments](#experiments) · [Quick start](#quick-start) · [Roadmap](#roadmap) · [Docs](#documentation)

</div>

---

## Why

Frontier agent harnesses (Claude Agent SDK, Claude Code, LangGraph, ...) can diagnose
production incidents, but on their own they:

| Gap | What JanusBench adds |
|---|---|
| Can't reach private context (metrics, logs, deploys) | Custom MCP servers behind one gateway |
| No way to know if they're good on *your* tasks | Evaluation harness, benchmark, CI regression gating |
| Only run when a human starts them | Alert-triggered headless runs with approval pauses |
| No governance | Policy gateway: permissions, budgets, approvals, audit, injection defense |

JanusBench does **not** build a new agent. It builds the layer around one, then uses that
layer to measure how agents behave.

## Architecture

```mermaid
flowchart LR
    A[Alert / CI trigger] --> R[Agent runtime<br/>harness x model]
    R -->|every tool call| G{{Gateway<br/>policy · approvals · budgets<br/>injection checks · traces}}
    G --> P[Prometheus MCP]
    G --> L[Loki MCP]
    G --> D[Deploys MCP]
    G --> M[Org memory MCP]
    G -. traces .-> E[Eval / CI layer<br/>replay · score · diff]
    E --> X[Reports with CIs]
```

The agent's only network path is the gateway, so policy is enforced by infrastructure, not
by prompts.

<details>
<summary><b>Workflow vs. agent split</b></summary>

```mermaid
flowchart LR
    alert --> triage --> investigate --> propose[propose fix] --> approval{{human approval}} --> execute --> verify --> summary
    subgraph agentic
      investigate
    end
```

LangGraph runs the deterministic outer workflow; the open-ended investigation step is handled
by the agent harness under test.
</details>

<details>
<summary><b>Adapters (one per harness, model set by config)</b></summary>

| Adapter | Harness | Role |
|---|---|---|
| `ClaudeSDKAdapter` | Claude Agent SDK | Primary |
| `LangGraphAdapter` | LangGraph ReAct | Comparison |
| `ReActAdapter` | Minimal hand-written loop | Control |
| `OpenAIAgentsAdapter` | OpenAI Agents SDK | Comparison |
| `SmolagentsAdapter` | smolagents | Stretch |

All implement `AgentAdapter.run(scenario, mcp_endpoint, budget) -> RunResult`.
</details>

## Experiments

| | Question | Design |
|---|---|---|
| **Exp A** | How much of agent performance comes from the harness vs. the model? | 4 harnesses x 5-6 models, screened on a dev set, finalised on a held-out set |
| **Exp B** | How much does the gateway reduce prompt-injection success, and at what cost? | Injection suite (logs, runbooks, alerts), with vs. without gateway; task success, latency, false positives |

Rigor: 5-10 repeats per scenario, bootstrap confidence intervals, held-out test set,
deterministic scoring first, cost and latency reported alongside accuracy.

## Quick start

```bash
git clone https://github.com/Akio168/JanusBench.git
cd JanusBench
uv sync                      # install dependencies
uv run pytest                # run tests
uv run pre-commit install    # lint/type/secret checks on commit
```

<details>
<summary><b>Development checks</b></summary>

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
```
</details>

<details>
<summary><b>Test world (Phase 1, needs Docker)</b></summary>

```bash
janusbench testbed up              # start services + observability stack
janusbench fault list              # list scenarios
janusbench fault inject db-pool    # break something, with ground truth
janusbench fault reset             # restore a healthy system
janusbench fault verify            # Docker-free check that every fault fires and recovers
```
</details>

<details>
<summary><b>Run an agent on a scenario (Phase 2)</b></summary>

```bash
janusbench mcp-serve                      # read-only Prometheus/Loki/deploys/postmortems tools
janusbench fault inject db-pool
janusbench run --scenario db-pool         # Claude Agent SDK harness -> RunResult JSON
janusbench alert-serve                    # Alertmanager webhook -> headless agent run
```

Needs Claude Code authentication and a Prometheus/Loki to query (the Docker testbed).
</details>

## Roadmap

- [x] **Phase 0:** foundations, contracts, design doc, threat model, CI
- [x] **Phase 1:** test world with 10 reproducible faults *(verified locally 10/10; Docker stack not yet run)*
- [ ] **Phase 2:** MCP servers and the first agent adapter *(built; live agent run pending)*
- [ ] **Phase 3:** gateway: policy, audit, network isolation
- [ ] **Phase 4:** JanusBench v1: 40-60 scenarios, runner, CI regression gating
- [ ] **Phase 5:** Exp A and Exp B
- [ ] **Phase 6:** dashboard, demo, report

Full detail in the [project plan](JanusBench-Project-Plan.md).

## Documentation

- [Project plan](JanusBench-Project-Plan.md)
- [Design doc](docs/design.md)
- [Threat model](docs/threat-model.md)
- [ADRs](docs/adr/)

## License

[MIT](LICENSE)
