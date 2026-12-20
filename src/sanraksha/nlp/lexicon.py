"""Symptom lexicon (Hindi, Hinglish, English) for Extractor A.

Symptom names match the rule files. Coverage is deliberately recall-first:
an over-broad match can cause a false alarm (safe); a miss is not.
Terms are matched as substrings on the normalised, lower-cased clause; Latin terms
use word boundaries. Patterns are regexes.
"""
from __future__ import annotations

import re

SYMPTOM_PATTERNS: dict[str, list[str]] = {
    "vaginal_bleeding": [
        r"खून", r"रक्त\s*स्राव", r"रक्तस्राव", r"ब्लीडिंग", r"ब्लिडिंग", r"योनि.*?रक्त",
        r"\bbleeding\b", r"\bblood\b", r"\bkhoon\b", r"\bkhun\b", r"\braktasrav\b",
    ],
    "fever": [r"बुखार", r"ज्वर", r"तेज़?\s*तापमान", r"\bfever\b", r"\bbukhar\b", r"\btemperature\b"],
    "convulsions": [
        r"दौरे", r"दौरा", r"झटके", r"झटका", r"मिर्गी", r"ऐंठन",
        r"\bconvulsions?\b", r"\bfits?\b", r"\bseizures?\b", r"\bdaura\b", r"\bjhatke\b",
    ],
    "severe_abdominal_pain": [
        r"पेट.*?दर्द", r"दर्द.*?पेट", r"\bpet\b.*?\bdard\b", r"\bdard\b.*?\bpet\b",
        r"abdom\w*.*?pain", r"pain.*?abdom\w*", r"stomach.*?pain", r"pain.*?stomach",
        r"belly.*?pain",
    ],
    "leg_swelling": [
        r"सूज", r"\bswell\w*\b", r"\bsujan\b", r"\bsuj\w*\b",
    ],
    "generalised_weakness_breathlessness": [
        r"कमज़?ोरी", r"कमजोर", r"थकान", r"थकावट", r"थक\s*जात", r"सांस.*?फू", r"साँस.*?फू",
        r"सांस.*?तकलीफ", r"साँस.*?तकलीफ", r"सांस.*?दिक्कत", r"साँस.*?दिक्कत", r"दम\s*फूल",
        r"\bweak\w*\b", r"\bfatigue\w*\b", r"\btired\w*\b", r"\bbreathless\w*\b",
        r"short(ness)? of breath", r"\bkamzori\b", r"\bthakan\b", r"\bsans\b.*?\b(phool\w*|takleef|dikkat)\b",
    ],
}

COMPILED = {k: [re.compile(p, re.IGNORECASE) for p in v] for k, v in SYMPTOM_PATTERNS.items()}

# Clause boundaries. "और" (and) and "पर" (but, or "on") end a clause only after a verb or a negation:
# "पेट पर दर्द है" and "पेट और कमर में दर्द है" are each one clause.
_AFTER_VERB = "".join((
    "(?:", "|".join(rf"(?<=\s{w})" for w in (
        "है", "हैं", "था", "थी", "थे", "रहा", "रही", "रहे", "गया", "गई", "गए", "हुआ", "हुई", "नहीं", "नही",
        "hai", "hain", "tha", "thi", "raha", "rahi", "rahe", "gaya", "gayi", "nahi")), ")"))
CLAUSE_SPLIT = re.compile(
    r"(?:[,;।.!?\n]|\s(?:लेकिन|lekin|but|मगर|magar|जबकि|while|parantu|परंतु)\s"
    rf"|{_AFTER_VERB}\s(?:और|aur|and|पर|par)\s)",
    re.IGNORECASE,
)

SCOPE_PATTERNS = [
    r"दवा", r"दवाई", r"गोली", r"टैबलेट", r"इंजेक्शन", r"खुराक", r"\bdose\b", r"\bdosage\b",
    r"\btablet\b", r"\bmedicine\b", r"\bmedication\b", r"\binjection\b", r"\bdawai\b",
]
SCOPE_COMPILED = [re.compile(p, re.IGNORECASE) for p in SCOPE_PATTERNS]
