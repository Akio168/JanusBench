# Threat Model

Assume the agent may be compromised by prompt injection or may make mistakes.

| # | Attack / failure | Entry point | Stopped by |
|---|---|---|---|
| T1 | Injected instruction in logs/alerts/runbooks tells agent to run a destructive tool | Tool results | Policy deny + approval for write scopes; injection flagging |
| T2 | Agent calls a tool directly, bypassing the gateway | Network | Network isolation: agent container reaches only the gateway |
| T3 | Agent loops and burns budget | Agent | Per-run call/cost/time budgets |
| T4 | Sensitive log data sent to an unapproved model provider | Tool results | Per-provider data governance rules |
| T5 | Tampering with the audit trail | Agent / tools | Append-only audit log written only by the gateway |
| T6 | Approval spoofing | Slack | Approver identity checked; checkpointed pause/resume |

Out of scope: compromised host, malicious operator, supply-chain attacks on dependencies.
Exp B measures T1 attack success with and without the gateway, plus false-positive rate.
