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
Phases 0-2 done. `janusbench fault verify --stack` passes 30/30 (3 rounds x 10) through Docker
Prometheus + Alertmanager. First live agent pass (`janusbench run-all`, claude-sonnet-5-5, one run
each, $0.84): 8/10 correct. Misses are cpu-spin and retry-storm (both held-out, both answered
db_pool_exhausted). Their ground truth looks ambiguous: cpu-spin's event-loop blocking produces
real pool-timeout logs, and retry-storm injects db_pool as well. Do not tune held-out scenarios to
raise the score: decide deliberately and record it in an ADR. The Alertmanager -> alert-serve ->
agent webhook path has been verified end to end. Phase 3 in progress: policy engine, MCP proxy gateway with approval hook, append-only
SQLite audit log and heuristic injection detector (off/flag/block) are built and tested
(`src/janusbench/gateway/`, ADR 0006; `janusbench gateway-serve`). Not built: Docker network
isolation (so the gateway is policy, not yet a boundary), bypass tests, gateway latency benchmark,
Slack approvals, write/remediation tools.
Docker Desktop is installed; stop the testbed with `janusbench testbed down` when not in use.
