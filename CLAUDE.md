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
Phase 0 and 1 done. `janusbench fault verify --stack` passes 10/10 through Docker Prometheus +
Alertmanager (one round); the local Docker-free `fault verify` passed 3 rounds before the 500ms
latency threshold change and has not been re-run since (Docker holds ports 8001-8003).
Phase 2 done: first live runs on db-pool and bad-deploy via the Claude Agent SDK (claude-sonnet-5-5)
both scored correct (8 and 3 tool calls, $0.11 and $0.05). Only 2 of 10 scenarios, 1 run each:
not yet a measurement. Phase 3 (gateway) is next.
