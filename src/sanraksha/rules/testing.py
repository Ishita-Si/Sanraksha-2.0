"""Run the positive/negative tests embedded in every rule (enforced in CI)."""
from __future__ import annotations

from sanraksha.core.case import Case
from sanraksha.core.schemas import State

from .conditions import evaluate_condition
from .loader import RuleSet

_STATES = {s.value for s in State}


def parse_case_string(spec: str) -> Case:
    """'vaginal_bleeding=present, bp_systolic=150' -> Case. Words are symptom states."""
    case = Case()
    for part in spec.split(","):
        name, _, val = part.strip().partition("=")
        name, val = name.strip(), val.strip()
        if not name or not val:
            raise ValueError(f"bad test case fragment {part!r}")
        if val in _STATES:
            case.symptoms[name] = State(val)
        else:
            case.fields[name] = float(val)
    weeks = case.fields.get("gestational_weeks")
    if weeks is not None:
        from sanraksha.core.case import trimester_from_weeks
        case.fields["trimester"] = float(trimester_from_weeks(weeks))
    return case


def run_rule_tests(ruleset: RuleSet) -> list[str]:
    """Return a list of failure messages (empty = all rule tests pass)."""
    failures: list[str] = []
    for rule in ruleset.rules:
        for spec in rule.tests.positive:
            if evaluate_condition(rule.when, parse_case_string(spec)) is not True:
                failures.append(f"{rule.id}: positive test did not fire: {spec}")
        for spec in rule.tests.negative:
            if evaluate_condition(rule.when, parse_case_string(spec)) is True:
                failures.append(f"{rule.id}: negative test fired: {spec}")
    return failures
