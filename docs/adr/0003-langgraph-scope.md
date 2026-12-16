# ADR 0003: LangGraph scope

**Status:** Accepted

**Context:** LangGraph is needed as a comparison harness for Exp A and, optionally, for
approval pause/resume.

**Decision:** LangGraph is (1) one `AgentAdapter` for Exp A and (2) the optional outer
workflow with checkpointing for approvals. The core eval pipeline does not depend on it.
LangChain is not used.

**Consequences:** Approvals can be cut without affecting Exp A or B.
