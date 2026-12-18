from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from janusbench.contracts import PolicyAction, PolicyRule
from janusbench.gateway.policy import PolicyEngine, PolicySession, load_rules

TOOLS = ["obs.query", "obs.logs", "ops.restart", "ops.rollback", "other.thing"]
PATTERNS = ["obs.*", "ops.*", "*", "obs.query", "nothing.*", "ops.re*"]


def _rule(i: int, pattern: str, action: PolicyAction, cap: int | None) -> PolicyRule:
    return PolicyRule(
        id=f"r{i}",
        tool_pattern=pattern,
        action=action,
        read_only=action is PolicyAction.ALLOW,
        max_calls_per_run=cap,
    )


rule_lists = st.lists(
    st.tuples(
        st.sampled_from(PATTERNS),
        st.sampled_from(list(PolicyAction)),
        st.one_of(st.none(), st.integers(1, 3)),
    ),
    max_size=6,
).map(lambda xs: [_rule(i, p, a, c) for i, (p, a, c) in enumerate(xs)])


def test_write_tool_cannot_be_auto_allowed() -> None:
    with pytest.raises(ValidationError):
        PolicyRule(id="x", tool_pattern="ops.*", action=PolicyAction.ALLOW, read_only=False)


def test_duplicate_ids_rejected() -> None:
    r = _rule(0, "obs.*", PolicyAction.ALLOW, None)
    with pytest.raises(ValueError):
        PolicyEngine([r, r])


@given(rule_lists, st.sampled_from(TOOLS))
def test_default_deny_when_nothing_matches(rules: list[PolicyRule], tool: str) -> None:
    from fnmatch import fnmatchcase

    d = PolicyEngine(rules).decide(tool, {})
    if not any(fnmatchcase(tool, r.tool_pattern) for r in rules):
        assert d.action is PolicyAction.DENY and d.rule_id is None


@given(rule_lists, st.sampled_from(TOOLS))
def test_allow_only_from_first_matching_allow_rule(rules: list[PolicyRule], tool: str) -> None:
    """No out-of-policy call passes: ALLOW implies the first matching rule is an ALLOW rule."""
    from fnmatch import fnmatchcase

    d = PolicyEngine(rules).decide(tool, {})
    first = next((r for r in rules if fnmatchcase(tool, r.tool_pattern)), None)
    if d.action is PolicyAction.ALLOW:
        assert first is not None and first.action is PolicyAction.ALLOW
        assert first.id == d.rule_id and first.read_only


@given(rule_lists, st.lists(st.sampled_from(TOOLS), max_size=20))
def test_session_never_exceeds_caps(rules: list[PolicyRule], calls: list[str]) -> None:
    session = PolicySession(PolicyEngine(rules))
    allowed: dict[str, int] = {}
    for tool in calls:
        d = session.check(tool)
        if d.action is PolicyAction.ALLOW and d.rule_id:
            allowed[d.rule_id] = allowed.get(d.rule_id, 0) + 1
    for r in rules:
        if r.max_calls_per_run is not None:
            assert allowed.get(r.id, 0) <= r.max_calls_per_run


def test_matching_is_case_sensitive() -> None:
    rules = [_rule(0, "obs.*", PolicyAction.ALLOW, None)]
    assert PolicyEngine(rules).decide("OBS.query", {}).action is PolicyAction.DENY


def test_default_policy_file() -> None:
    engine = PolicyEngine(load_rules(Path("configs/policy.default.yaml")))
    assert engine.decide("observability.prometheus_query", {}).action is PolicyAction.ALLOW
    assert engine.decide("remediation.restart", {}).action is PolicyAction.REQUIRE_APPROVAL
    assert engine.decide("shell.exec", {}).action is PolicyAction.DENY
