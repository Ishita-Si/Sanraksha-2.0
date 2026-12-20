"""Case builder: validated facts -> Case. Missing stays unknown, never defaulted."""
from __future__ import annotations

from dataclasses import dataclass, field

from .schemas import CaseFacts, State, Uncertainty

# present beats absent beats unknown: if extractors/segments conflict, fail toward referral.
_STATE_PRIORITY = {State.PRESENT: 2, State.ABSENT: 1, State.UNKNOWN: 0}


@dataclass
class Case:
    fields: dict[str, float | None] = field(default_factory=dict)
    symptoms: dict[str, State] = field(default_factory=dict)
    derived: dict[str, str] = field(default_factory=dict)  # name -> how it was derived
    uncertainty: list[Uncertainty] = field(default_factory=list)

    def get_field(self, name: str) -> float | None:
        return self.fields.get(name)

    def get_symptom(self, name: str) -> State:
        return self.symptoms.get(name, State.UNKNOWN)


def trimester_from_weeks(weeks: float) -> int:
    """Conventional boundaries: <14 wk = 1st, 14-27 = 2nd, 28+ = 3rd (see DECISIONS.md)."""
    if weeks < 14:
        return 1
    if weeks < 28:
        return 2
    return 3


def build_case(facts: CaseFacts) -> Case:
    case = Case(uncertainty=list(facts.uncertainty))
    case.fields["gestational_weeks"] = facts.gestational_weeks.value
    for name, fact in facts.vitals.items():
        case.fields[name] = fact.value

    weeks = case.fields["gestational_weeks"]
    if weeks is not None:
        case.fields["trimester"] = float(trimester_from_weeks(weeks))
        case.derived["trimester"] = f"derived from gestational_weeks={weeks:g}"
    else:
        case.fields["trimester"] = None

    for s in facts.symptoms:
        prev = case.symptoms.get(s.name)
        if prev is None or _STATE_PRIORITY[s.state] > _STATE_PRIORITY[prev]:
            if prev is not None and {prev, s.state} == {State.PRESENT, State.ABSENT}:
                case.uncertainty.append(
                    Uncertainty(field=s.name, note="conflicting present/absent; treated as present")
                )
            case.symptoms[s.name] = s.state
        elif {prev, s.state} == {State.PRESENT, State.ABSENT}:
            case.uncertainty.append(
                Uncertainty(field=s.name, note="conflicting present/absent; treated as present")
            )
    return case
