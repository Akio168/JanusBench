# ADR 0004: Simulated DB pool and cache in the testbed

**Status:** Accepted

**Context:** Faults must reproduce 10/10 times with ground truth, and the testbed should be
testable without Docker. Real Postgres/Redis failure modes are timing-dependent.

**Decision:** The three FastAPI services simulate the DB connection pool and cache in-process.
Faults are applied via `POST /admin/fault` and cleared via `POST /admin/reset`. Real
Postgres/Redis (and Toxiproxy) can be added later for scenarios that need them.

**Consequences:** Deterministic, fast, unit-testable faults. Signals (metrics, JSON logs)
are real and flow through Prometheus/Loki, but low-level infrastructure realism is reduced.
This is a limitation to state in the write-up.
