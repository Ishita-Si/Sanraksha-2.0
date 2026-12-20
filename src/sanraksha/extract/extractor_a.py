"""Extractor A: lexicon + negation scope + number regexes. Deterministic baseline."""
from __future__ import annotations

import re

from sanraksha.core.schemas import CaseFacts, FieldFact, State, SymptomFact
from sanraksha.nlp.negation import find_mentions
from sanraksha.nlp.normalize import normalize

_WEEKS = re.compile(
    r"(\d{1,2})\s*(?:हफ्ते|हफ़्ते|हफ्ता|सप्ताह|weeks?|wks?|wk|hafte)", re.IGNORECASE
)
_BP_SLASH = re.compile(r"\b(\d{2,3})\s*/\s*(\d{2,3})\b")
_BP_WORD = re.compile(r"(?:\bbp\b|बीपी|ब्लड\s*प्रेशर|blood\s*pressure)\D{0,12}(\d{2,3})\s+(\d{2,3})\b",
                      re.IGNORECASE)


class ExtractorA:
    name = "extractor_a"

    def extract(self, text: str) -> CaseFacts:
        norm = normalize(text)
        facts = CaseFacts()

        # --- numbers ---
        m = _WEEKS.search(norm)
        if m:
            weeks = int(m.group(1))
            if 1 <= weeks <= 45:
                facts.gestational_weeks = FieldFact(
                    value=float(weeks), evidence=m.group(0), source=self.name)
        bp = _BP_SLASH.search(norm) or _BP_WORD.search(norm)
        if bp:
            sys_, dia = int(bp.group(1)), int(bp.group(2))
            if 50 <= sys_ <= 300 and 20 <= dia <= 200 and sys_ > dia:
                facts.vitals["bp_systolic"] = FieldFact(value=float(sys_), evidence=bp.group(0),
                                                        source=self.name)
                facts.vitals["bp_diastolic"] = FieldFact(value=float(dia), evidence=bp.group(0),
                                                         source=self.name)

        # --- symptoms ---
        found: dict[str, SymptomFact] = {}
        for m in find_mentions(norm):
            prev = found.get(m.name)
            # present beats absent across mentions (fail toward referral)
            if prev is None or (m.state == State.PRESENT and prev.state == State.ABSENT):
                found[m.name] = SymptomFact(name=m.name, state=m.state, evidence=m.evidence,
                                            source=self.name)
        facts.symptoms = list(found.values())
        return facts
