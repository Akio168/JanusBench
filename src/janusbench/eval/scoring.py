"""Deterministic scoring: the agent must end its answer with 'ROOT_CAUSE: <label>'."""

from __future__ import annotations

import re

from janusbench.contracts import Outcome, Scenario

_PATTERN = re.compile(r"ROOT_CAUSE:\s*([a-z_]+)")


def extract_label(answer: str) -> str | None:
    matches = _PATTERN.findall(answer)
    return matches[-1] if matches else None


def score(scenario: Scenario, answer: str) -> Outcome:
    label = extract_label(answer)
    return Outcome.CORRECT if label == scenario.root_cause else Outcome.INCORRECT
