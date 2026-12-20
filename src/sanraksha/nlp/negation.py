"""Decide whether each symptom mention is negated (DECISIONS.md D-017).

ASR text often has no punctuation, so a negation must never spread over a whole utterance.
It attaches to a symptom only when every word between the two is a known filler word. Any
other word breaks the link and the symptom stays PRESENT: a false alarm is safer than a miss.

  Hindi:    symptom ... नहीं      "बुखार नहीं है खून आ रहा है" -> fever absent, bleeding present
  English:  no/not ... symptom    "no fever she has bleeding"
  Lists:    "बुखार या दौरा नहीं है", "no fever or bleeding"   -> both absent
  Continuing: "खून बंद नहीं हो रहा", "सूजन नहीं उतर रही"       -> present
  Reversed: "बुखार नहीं था अब है"                             -> present
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sanraksha.core.schemas import State

from .lexicon import CLAUSE_SPLIT, COMPILED


def _words(text: str) -> frozenset[str]:
    return frozenset(unicodedata.normalize("NFC", text).split())


# Negations that follow the symptom, and those that come before it. Exact word matches.
# "ना" is in neither: it also means "isn't it?" (D-007).
POST_NEG = _words("नहीं नही नहि नहीँ nahi nahin")
PRE_NEG = _words("no not without never denies deny doesn doesnt hasn hasnt didn didnt न बिना bina")

# The only words allowed between a symptom and a negation that follows it.
POST_FILLER = _words(
    "आ हो पड़ ही भी तो कुछ कोई अभी तक कभी की का बिल्कुल बिलकुल महसूस होती होता "
    "दिक्कत समस्या शिकायत परेशानी तकलीफ वगैरह वुखार "
    "aa ho pad hi bhi to toh kuch koi abhi tak kabhi ki ka bilkul dikkat samasya shikayat takleef"
)
# The only words allowed between a negation and a symptom that follows it.
PRE_FILLER = _words(
    "t any a the of in her has have had having signs sign symptoms complaint complaints history "
    "severe excessive heavy vaginal leg legs feet पेट पैरों pairon कोई koi"
)
LIST_WORD = _words("या ya or nor")

# Directly after the negation: "not going down", so the symptom continues.
CONTINUES = re.compile(
    r"^(?:बंद|रुक|रूक|थम|उतर|कम$|घट|ठीक|सह|बर्दाश्त|जा$|जात|गया$|गई$|गयी$|गए$|छूट|कंट्रोल|"
    r"band|ruk|tham|utar|utr|kam$|ghat|theek|thik|sah|bardasht|ja$|jaa$|jat|gaya$|gayi$|"
    r"stop|reduc|better|improv|going|gone|control|subsid|settl|bear)"
)
NOW = _words("अब आज अभी फिर ab aaj abhi phir now")
HAPPENING = _words("है हैं हो हुआ हुई आ आया hai hain ho hua hui aa aaya is has again")


@dataclass(frozen=True)
class Mention:
    name: str
    start: int  # first token
    end: int    # last token
    state: State
    evidence: str


def _find(clause: list[str], offset: int) -> list[tuple[str, int, int]]:
    """Symptom matches in one clause, as (name, first token, last token)."""
    text, bounds, pos = " ".join(clause), [], 0
    for tok in clause:
        bounds.append((pos, pos + len(tok)))
        pos += len(tok) + 1
    found = set()
    for name, patterns in COMPILED.items():
        for pattern in patterns:
            for m in pattern.finditer(text):
                hit = [i for i, (a, b) in enumerate(bounds) if a < m.end() and b > m.start()]
                found.add((name, offset + hit[0], offset + hit[-1]))
    return sorted(found, key=lambda f: (f[1], f[2], f[0]))


class _Scan:
    """Tokens of the whole text; None marks a clause boundary."""

    def __init__(self, text: str):
        self.toks: list[str | None] = []
        self.found: list[tuple[str, int, int]] = []
        for clause in CLAUSE_SPLIT.split(text.lower()):
            words = clause.split()
            if words:
                self.found += _find(words, len(self.toks))
                self.toks += [*words, None]

    def _at(self, i: int) -> str | None:
        return self.toks[i] if 0 <= i < len(self.toks) else None

    def _starts_mention(self, i: int) -> bool:
        return any(s == i for _, s, _ in self.found)

    def _continues(self, i: int) -> bool:
        tok = self._at(i)
        return bool(tok and CONTINUES.match(tok)) and not self._starts_mention(i)

    def _reversed_later(self, i: int) -> bool:
        """'... नहीं था, (लेकिन) अब है': denied earlier, true now."""
        while i < len(self.toks) and not self._starts_mention(i):
            if self._at(i) in NOW and self._at(i + 1) in HAPPENING:
                return True
            i += 1
        return False

    def negated_after(self, end: int) -> bool:
        i = end + 1
        while True:
            tok = self._at(i)
            if tok is None:
                return False
            if tok in POST_NEG:
                return not self._continues(i + 1) and not self._reversed_later(i + 1)
            if tok in ("is", "was") and self._at(i + 1) == "not":
                return self._at(i + 2) in ("there", "present", "seen")
            if tok in LIST_WORD:  # "A या B नहीं": A shares B's negation
                ends = [e for _, s, e in self.found if s == i + 1]
                return bool(ends) and self.negated_after(max(ends))
            if tok not in POST_FILLER:
                return False
            i += 1

    def negation_before(self, start: int) -> int | None:
        """Index of the negation that covers a symptom starting at `start`."""
        i = start - 1
        while True:
            tok = self._at(i)
            if tok is None:
                return None
            if tok in PRE_NEG:
                return i
            if tok in LIST_WORD:  # "no A or B": B shares A's negation
                starts = [s for _, s, e in self.found if e == i - 1]
                return self.negation_before(min(starts)) if starts else None
            if tok not in PRE_FILLER:
                return None
            i -= 1

    def negated(self, start: int, end: int) -> bool:
        inside = [i for i in range(start, end + 1) if self._at(i) in POST_NEG | PRE_NEG]
        if inside:
            # "दर्द नहीं है पेट में" denies it; any other negation inside a match is about
            # something else ("पेट में सूजन नहीं है सिर दर्द है"), so do not trust it.
            return inside == [start + 1] and self._at(start) in ("दर्द", "dard") \
                and not self._continues(start + 2)
        if self.negated_after(end):
            return True
        return self.negation_before(start) is not None and not self._continues(end + 1) \
            and not self._reversed_later(end + 1)

    def evidence(self, start: int, end: int) -> str:
        """The words around this mention, stopping at neighbouring mentions."""
        a = start
        while self._at(a - 1) is not None and not any(s <= a - 1 <= e for _, s, e in self.found):
            a -= 1
        if a and self._at(a - 1) is not None:  # words after another symptom belong to it
            before = self.negation_before(start)
            a = start if before is None else max(a, before)
        b = end
        while self._at(b + 1) is not None and not self._starts_mention(b + 1):
            b += 1
        return " ".join(t for t in self.toks[a:b + 1] if t)


def find_mentions(normalised_text: str) -> list[Mention]:
    """Every symptom mention in normalised text, in order, with its state."""
    scan = _Scan(normalised_text)
    return [
        Mention(name, s, e, State.ABSENT if scan.negated(s, e) else State.PRESENT,
                scan.evidence(s, e))
        for name, s, e in scan.found
    ]
