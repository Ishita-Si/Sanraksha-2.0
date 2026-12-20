"""Deterministic rule evaluation and aggregation. The only place a risk decision is made."""
from __future__ import annotations

from sanraksha.core.case import Case
from sanraksha.core.schemas import (
    SEVERITY_RANK,
    Assessment,
    Decision,
    FiredRule,
    Localized,
    RuleSource,
    State,
)

from .conditions import evaluate_condition, validate_condition
from .loader import Rule, RuleSet


def _evidence(rule: Rule, case: Case) -> list[str]:
    fields, symptoms = validate_condition(rule.when)
    out = [f"{s}: {case.get_symptom(s).value}" for s in sorted(symptoms)
           if case.get_symptom(s) != State.UNKNOWN]
    for f in sorted(fields):
        v = case.get_field(f)
        if v is not None:
            out.append(f"{f}: {v:g}")
    return out


def _is_missing(name: str, case: Case) -> bool:
    """A required name is missing if it is neither a known field nor a known symptom."""
    return case.get_field(name) is None and case.get_symptom(name) == State.UNKNOWN


def evaluate(case: Case, ruleset: RuleSet) -> Assessment:
    fired: list[FiredRule] = []
    missing: list[str] = []
    follow_ups: list[Localized] = []

    for rule in ruleset.rules:
        result = evaluate_condition(rule.when, case)
        if result is True:
            src = ruleset.sources[rule.source.ref]
            fired.append(FiredRule(
                id=rule.id, name=rule.name, severity=rule.severity,
                evidence=_evidence(rule, case),
                source=RuleSource(doc=src.title, page=rule.source.page),
                rationale=rule.rationale,
            ))
        elif result is None:
            # Could not be evaluated. Ask only for the fields the rule says it needs.
            for f in rule.requires:
                if _is_missing(f, case) and f not in missing:
                    missing.append(f)
                    if rule.follow_up and rule.follow_up not in follow_ups:
                        follow_ups.append(rule.follow_up)

    fired.sort(key=lambda r: -SEVERITY_RANK[r.severity])
    if fired:
        decision = fired[0].severity  # highest severity wins; fail toward referral
    elif missing:
        decision = Decision.INSUFFICIENT_INFO
    else:
        decision = Decision.MONITOR

    return Assessment(
        decision=decision, fired_rules=fired, missing_critical_fields=missing,
        follow_up_questions=follow_ups, uncertainty=case.uncertainty,
        rules_version=ruleset.rules_version,
    )


def symptom_names(ruleset: RuleSet) -> list[str]:
    """Every symptom name that at least one rule looks at (the extractors' vocabulary)."""
    names: set[str] = set()
    for rule in ruleset.rules:
        names |= validate_condition(rule.when)[1]
    return sorted(names)
