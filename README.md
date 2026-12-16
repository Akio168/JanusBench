# JanusBench

A control plane and benchmark for safe, measurable production AI agents.

JanusBench puts a policy gateway, tracing, and an evaluation harness around an AI agent that
responds to production incidents, then uses that platform to run two experiments:

- **Exp A:** harness vs. model. How much of agent performance comes from the harness?
- **Exp B:** gateway security. How much does a policy gateway reduce prompt-injection success,
  and what does it cost?

See [JanusBench-Project-Plan.md](JanusBench-Project-Plan.md) for the full plan and
[docs/](docs/) for the design doc, threat model, and ADRs.

## Status

Phase 0 (foundations and design). Contracts and CI skeleton are in place.

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
uv run pre-commit install
```
