"""Merge extractor outputs. Recall-first for danger signs; disagreements are recorded."""
from __future__ import annotations

from sanraksha.core.schemas import CaseFacts, FieldFact, State, SymptomFact, Uncertainty

_PRI = {State.PRESENT: 2, State.ABSENT: 1, State.UNKNOWN: 0}


def _merge_field(name: str, a: FieldFact, b: FieldFact, unc: list[Uncertainty]) -> FieldFact:
    if a.value is None:
        return b
    if b.value is None:
        return a
    if a.value == b.value:
        return FieldFact(value=a.value, evidence=a.evidence, source="both")
    unc.append(Uncertainty(field=name, note=f"extractors disagree: A={a.value:g}, B={b.value:g}; used A"))
    return a


def merge(a: CaseFacts, b: CaseFacts) -> CaseFacts:
    unc = list(a.uncertainty) + list(b.uncertainty)
    out = CaseFacts()
    out.gestational_weeks = _merge_field("gestational_weeks", a.gestational_weeks,
                                         b.gestational_weeks, unc)
    for key in set(a.vitals) | set(b.vitals):
        out.vitals[key] = _merge_field(key, a.vitals.get(key, FieldFact()),
                                       b.vitals.get(key, FieldFact()), unc)

    sa = {s.name: s for s in a.symptoms}
    sb = {s.name: s for s in b.symptoms}
    for name in sorted(set(sa) | set(sb)):
        x, y = sa.get(name), sb.get(name)
        if x is None or y is None:
            out.symptoms.append(x or y)  # type: ignore[arg-type]
            continue
        if x.state == y.state:
            out.symptoms.append(SymptomFact(name=name, state=x.state,
                                            evidence=x.evidence or y.evidence, source="both"))
            continue
        winner = x if _PRI[x.state] >= _PRI[y.state] else y  # present > absent > unknown
        if State.UNKNOWN not in (x.state, y.state):
            unc.append(Uncertainty(field=name, note="extractors disagree"))
        out.symptoms.append(SymptomFact(name=name, state=winner.state,
                                        evidence=winner.evidence, source=winner.source))
    out.uncertainty = unc  # set last: pydantic copies lists, so appends above must land here
    return out
