"""Text normaliser: Devanagari digits, Hindi/English number words, Hinglish spellings, BP.

Pure functions only. Example: "एक सौ चालीस बटा नब्बे" -> "140/90".
"""
from __future__ import annotations

import re
import unicodedata

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _canon(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ---- Hindi number words 0-99 (spelling variants share a value) ----
_HI_NUMBERS: dict[str, int] = {}


def _add(value: int, *words: str) -> None:
    for w in words:
        _HI_NUMBERS[_canon(w)] = value


for _v, _ws in enumerate([
    ["शून्य"], ["एक"], ["दो"], ["तीन"], ["चार"], ["पाँच", "पांच"], ["छह", "छः", "छ", "छे"],
    ["सात"], ["आठ"], ["नौ"], ["दस"], ["ग्यारह"], ["बारह"], ["तेरह"], ["चौदह"],
    ["पंद्रह", "पन्द्रह", "पंदरह"], ["सोलह"], ["सत्रह"], ["अठारह"], ["उन्नीस"],
    ["बीस"], ["इक्कीस"], ["बाईस", "बाइस"], ["तेईस", "तेइस"], ["चौबीस"], ["पच्चीस"],
    ["छब्बीस"], ["सत्ताईस", "सताईस"], ["अट्ठाईस", "अठाईस", "अट्ठाइस"], ["उनतीस"],
    ["तीस"], ["इकतीस"], ["बत्तीस"], ["तैंतीस", "तेंतीस"], ["चौंतीस", "चौतीस"],
    ["पैंतीस", "पैतीस"], ["छत्तीस"], ["सैंतीस", "सैतीस"], ["अड़तीस", "अठतीस"], ["उनतालीस"],
    ["चालीस"], ["इकतालीस"], ["बयालीस"], ["तैंतालीस", "तेंतालीस"], ["चौवालीस", "चवालीस", "चौंवालीस"],
    ["पैंतालीस", "पैतालीस"], ["छियालीस"], ["सैंतालीस", "सैतालीस"], ["अड़तालीस"], ["उनचास"],
    ["पचास"], ["इक्यावन"], ["बावन"], ["तिरपन", "तिरेपन"], ["चौवन", "चौअन"], ["पचपन"],
    ["छप्पन"], ["सत्तावन"], ["अट्ठावन", "अठावन"], ["उनसठ"],
    ["साठ"], ["इकसठ"], ["बासठ"], ["तिरसठ"], ["चौंसठ", "चौसठ"], ["पैंसठ", "पैसठ"],
    ["छियासठ"], ["सड़सठ"], ["अड़सठ"], ["उनहत्तर"],
    ["सत्तर"], ["इकहत्तर"], ["बहत्तर"], ["तिहत्तर"], ["चौहत्तर"], ["पचहत्तर"],
    ["छिहत्तर"], ["सतहत्तर"], ["अठहत्तर"], ["उन्यासी", "उनासी"],
    ["अस्सी"], ["इक्यासी"], ["बयासी"], ["तिरासी"], ["चौरासी"], ["पचासी"],
    ["छियासी"], ["सत्तासी"], ["अट्ठासी", "अठासी"], ["नवासी"],
    ["नब्बे"], ["इक्यानवे"], ["बानवे"], ["तिरानवे"], ["चौरानवे"], ["पचानवे"],
    ["छियानवे"], ["सत्तानवे"], ["अट्ठानवे", "अठानवे"], ["निन्यानवे", "निन्यानबे"],
]):
    _add(_v, *_ws)

_HUNDRED = {_canon("सौ"), _canon("सो")}
_HALF_HUNDRED = {_canon("डेढ़"), _canon("डेढ")}  # "डेढ़ सौ" = 150

_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
            "seventy": 70, "eighty": 80, "ninety": 90}
_EN_NUMBERS = {w: i for i, w in enumerate(_EN_ONES)} | _EN_TENS

# Hinglish spelling variants -> one canonical spelling used by the lexicon.
HINGLISH = {
    "bukhaar": "bukhar", "bukar": "bukhar", "bukhar": "bukhar",
    "sujan": "sujan", "soojan": "sujan", "sujhan": "sujan",
    "dard": "dard", "dardd": "dard",
    "nahin": "nahi", "nai": "nahi", "nhi": "nahi", "nahee": "nahi", "nahi": "nahi",
    "bleeding": "bleeding", "bleding": "bleeding", "blding": "bleeding",
    "kamzori": "kamzori", "kamjori": "kamzori", "kamjor": "kamzori",
    "saans": "sans", "sans": "sans", "saas": "sans",
    "pait": "pet", "pet": "pet",
    "hafte": "hafte", "hafta": "hafte", "haftey": "hafte",
}

# Words, plus clause punctuation kept as its own token (negation must not cross a clause).
_TOKEN = re.compile(r"[^\s,;.!?।|()\[\]\"':]+|[,;.!?।]")
_BY = {"बटा", "by", "upon", "over", "baata", "bata"}


def devanagari_digits_to_ascii(text: str) -> str:
    return text.translate(_DEV_DIGITS)


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


def _num_token(tok: str):
    t = _canon(tok).lower()
    if t in _HI_NUMBERS:
        return _HI_NUMBERS[t]
    if t in _EN_NUMBERS:
        return _EN_NUMBERS[t]
    return None


def _hi_number_phrases(tokens: list[str]) -> list[str]:
    """Collapse number-word runs into digits: [एक, सौ, चालीस] -> ['140']."""
    out: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = _canon(tokens[i])
        low = tok.lower()
        # "डेढ़ सौ" -> 150
        if tok in _HALF_HUNDRED and i + 1 < n and _canon(tokens[i + 1]) in _HUNDRED:
            out.append("150")
            i += 2
            continue
        val = _num_token(tok)
        # English tens + ones: "thirty four"
        if low in _EN_TENS and i + 1 < n:
            nxt = _canon(tokens[i + 1]).lower()
            if nxt in _EN_NUMBERS and 1 <= _EN_NUMBERS[nxt] <= 9:
                out.append(str(_EN_TENS[low] + _EN_NUMBERS[nxt]))
                i += 2
                continue
        if val is not None and val < 10 and i + 1 < n and _canon(tokens[i + 1]) in _HUNDRED:
            total = val * 100
            i += 2
            if i < n:
                tail = _num_token(tokens[i])
                if tail is not None and tail < 100 and (tail >= 10 or tokens[i] in _HI_NUMBERS):
                    total += tail
                    i += 1
            out.append(str(total))
            continue
        if tok in _HUNDRED:  # bare "सौ" = 100 (+ optional tail)
            total = 100
            i += 1
            if i < n:
                tail = _num_token(tokens[i])
                if tail is not None and tail < 100:
                    total += tail
                    i += 1
            out.append(str(total))
            continue
        if val is not None:
            # A bare English "one" is usually a pronoun ("no one"); only tens+one is a number.
            out.append(tokens[i] if low == "one" else str(val))
            i += 1
            continue
        out.append(tokens[i])
        i += 1
    return out


def normalize(text: str) -> str:
    """Normalise a transcript for extraction. Idempotent."""
    text = _canon(text)
    text = devanagari_digits_to_ascii(text)
    toks = _tokens(text)
    toks = _hi_number_phrases(toks)
    toks = [HINGLISH.get(t.lower(), t) if t.isascii() else t for t in toks]
    # "140 बटा 90" -> "140/90"
    joined: list[str] = []
    i = 0
    while i < len(toks):
        if (i + 2 < len(toks) and toks[i].isdigit() and toks[i + 1].lower() in _BY
                and toks[i + 2].isdigit()):
            joined.append(f"{toks[i]}/{toks[i + 2]}")
            i += 3
            continue
        joined.append(toks[i])
        i += 1
    return " ".join(joined)
