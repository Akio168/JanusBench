# CLAUDE.md

JanusBench: a control plane (policy gateway, tracing, eval CI) and benchmark for production
AI agents. Focus is Exp A (harness x model) and Exp B (gateway security). Read
the private local plan `JanusBench-Project-Plan.md` (gitignored, may be absent) for scope and
phases; `docs/` for design, threat model, ADRs.

## Commands
```bash
uv sync
uv run ruff check . && uv run ruff format .
uv run pyright          # strict
uv run pytest
```
Run all four before committing. CI runs the same.

## Conventions
- Python 3.12+, pydantic v2, src layout (`src/janusbench/`). Contracts first: add or change
  types in `src/janusbench/contracts/` before implementations, with tests.
- Strict typing; no untyped defs. Prefer `Field(default_factory=list[T])` for typed defaults.
- Model choice lives in config, never in code. Only adapters are model-coupled.
- Guarantees come from infrastructure (network isolation), not prompts.
- Everything reproducible: pinned versions, seeded scenarios, config in files.
- Major decisions get an ADR in `docs/adr/` (next number, Status/Context/Decision/Consequences).
- Secrets only in `.env` (gitignored). Never commit keys.

## Ownership
Scaffolding (testbed services, Docker, configs, CI, dashboard) can be generated freely.
The gateway policy engine, eval scoring/statistics and injection detection are the core
contribution: keep them small, tested (incl. hypothesis property tests), and understood.

## Scoring rules
Deterministic scoring first. Any LLM judge must be validated against human labels.
Tool-call-validity failures are reported separately from wrong diagnoses.
Held-out scenarios are never used for prompt tuning.

## Git
Branch from `main`, small commits. No `Co-Authored-By` or other Claude attribution in commit
messages. `JanusBench-Project-Plan.md` is private: gitignored, never commit or link to it.
Ask before pushing, force-pushing, or changing CI/repo settings.

## Phase status
Phase 0 done. Phase 1 done locally: `janusbench fault verify` passes 10/10 scenarios x 3 rounds
against real local processes. The Docker stack (Prometheus/Alertmanager/Loki/Grafana) is written
but has not run, because Docker is not installed on the dev machine: say so when reporting.
Phase 2 built and unit-tested (MCP tools over real HTTP, ClaudeSDKAdapter with a fake query,
alert receiver). No live agent run yet: it needs Claude auth, API spend and the Docker stack.
