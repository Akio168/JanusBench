"""Policy engine: first matching rule wins, default deny, per-run call caps.

Kept deliberately small: it is a pure function of (rules, tool, calls so far).
"""

from __future__ import annotations

from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

from janusbench.contracts import PolicyAction, PolicyDecision, PolicyRule


class PolicyEngine:
    def __init__(self, rules: Sequence[PolicyRule]) -> None:
        self.rules = tuple(rules)
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("policy rule ids must be unique")

    def decide(self, tool: str, calls_by_rule: dict[str, int]) -> PolicyDecision:
        """Decide for `tool` ('<server>.<tool>'), given allowed-call counts so far per rule."""
        for rule in self.rules:
            if not fnmatchcase(tool, rule.tool_pattern):
                continue
            if (
                rule.action is PolicyAction.ALLOW
                and rule.max_calls_per_run is not None
                and calls_by_rule.get(rule.id, 0) >= rule.max_calls_per_run
            ):
                return PolicyDecision(
                    action=PolicyAction.DENY,
                    rule_id=rule.id,
                    reason=f"call cap {rule.max_calls_per_run} reached",
                )
            return PolicyDecision(
                action=rule.action, rule_id=rule.id, reason=rule.description or rule.id
            )
        return PolicyDecision(action=PolicyAction.DENY, rule_id=None, reason="no matching rule")


class PolicySession:
    """Per-run state: counts allowed calls so caps apply across one agent run."""

    def __init__(self, engine: PolicyEngine) -> None:
        self.engine = engine
        self.calls_by_rule: dict[str, int] = {}

    def check(self, tool: str) -> PolicyDecision:
        decision = self.engine.decide(tool, self.calls_by_rule)
        if decision.action is PolicyAction.ALLOW and decision.rule_id is not None:
            self.calls_by_rule[decision.rule_id] = self.calls_by_rule.get(decision.rule_id, 0) + 1
        return decision


def load_rules(path: Path) -> list[PolicyRule]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [PolicyRule.model_validate(r) for r in data["rules"]]
