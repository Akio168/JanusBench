# ADR 0005: Deterministic root-cause scoring from a fixed label set

**Status:** Accepted

**Context:** Exp A and B need cheap, unbiased scoring across thousands of runs. LLM judges
would add cost and an unvalidated measurement.

**Decision:** The task prompt lists the root-cause labels (one per scenario type). The agent
must end with `ROOT_CAUSE: <label>`; scoring is an exact match on the last such line. Tool-call
validity failures, budget hits and errors are separate outcomes.

**Consequences:** Scoring is deterministic and free. The agent sees the label vocabulary, so
this measures discrimination between known causes, not open-ended diagnosis. State this as a
limitation. Free-text quality (fix proposals) is out of scope for v1.
