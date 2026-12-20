"""Fill the fixed templates from an assessment (hi and en)."""
from __future__ import annotations

from sanraksha.core.schemas import Assessment, CaseFacts, Decision, Localized, State

from . import templates as T


def _h(key: str, lang: str) -> str:
    return getattr(T.HEADINGS[key], lang)


def render_summary(assessment: Assessment, facts: CaseFacts, transcript: str, lang: str,
                   out_of_scope: bool = False, bp_not_assessed: bool = False) -> str:
    L = lambda x: getattr(x, lang)
    lines: list[str] = []
    lines.append(f"**{_h('decision', lang)}: {L(T.DECISION_LABEL[assessment.decision])}**")
    note: Localized | None = T.DECISION_NOTE.get(assessment.decision)
    if note:
        lines.append(L(note))

    if assessment.fired_rules:
        lines += ["", f"{_h('reasons', lang)}:"]
        for r in assessment.fired_rules:
            ev = "; ".join(r.evidence)
            lines.append(f"- [{r.id}] {L(r.rationale)} "
                         f"({_h('source', lang)}: {r.source.doc}, {_h('page', lang)} {r.source.page}"
                         f"{'; ' + ev if ev else ''})")

    lines += ["", f"{_h('heard', lang)}: {transcript or '-'}", "", f"{_h('understood', lang)}:"]
    w = facts.gestational_weeks.value
    if w is not None:
        lines.append(f"- {_h('weeks', lang)}: {w:g}")
    sys_, dia = facts.vitals.get("bp_systolic"), facts.vitals.get("bp_diastolic")
    if sys_ and dia and sys_.value is not None and dia.value is not None:
        lines.append(f"- {_h('bp', lang)}: {sys_.value:g}/{dia.value:g}")
    for s in facts.symptoms:
        if s.state != State.UNKNOWN:
            label = T.SYMPTOM_LABEL.get(s.name)
            lines.append(f"- {L(label) if label else s.name}: {L(T.STATE_LABEL[s.state])}")
    if len(lines) and lines[-1].endswith(":"):
        lines.append("-")

    if assessment.missing_critical_fields and assessment.decision != Decision.MONITOR:
        lines += ["", f"{_h('missing', lang)}:"]
        for f in assessment.missing_critical_fields:
            label = T.SYMPTOM_LABEL.get(f)
            lines.append(f"- {L(label) if label else f}")
    if assessment.follow_up_questions:
        lines += ["", f"{_h('ask', lang)}:"]
        lines += [f"- {L(q)}" for q in assessment.follow_up_questions]
    if assessment.uncertainty:
        lines += ["", f"{_h('uncertain', lang)}:"]
        lines += [f"- {u.field}: {u.note}" for u in assessment.uncertainty]
    if bp_not_assessed:
        lines += ["", L(T.BP_NOT_ASSESSED)]
    if out_of_scope:
        lines += ["", L(T.OUT_OF_SCOPE)]
    lines += ["", f"_{L(T.DISCLAIMER)}_"]
    return "\n".join(lines)


def render_both(assessment: Assessment, facts: CaseFacts, transcript: str,
                out_of_scope: bool = False, bp_not_assessed: bool = False) -> Localized:
    return Localized(
        hi=render_summary(assessment, facts, transcript, "hi", out_of_scope, bp_not_assessed),
        en=render_summary(assessment, facts, transcript, "en", out_of_scope, bp_not_assessed),
    )
