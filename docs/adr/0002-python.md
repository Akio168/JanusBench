# ADR 0002: Python 3.12+ with uv, pydantic, strict typing

**Status:** Accepted

**Context:** All target harnesses (Claude Agent SDK, LangGraph, OpenAI Agents SDK) and the
stats stack (numpy/scipy/pandas) are Python-first.

**Decision:** Python 3.12+, uv, ruff, pyright (strict), pydantic v2 contracts, pytest + hypothesis.

**Consequences:** One language across gateway, adapters, and eval; contracts are validated
at every boundary.
