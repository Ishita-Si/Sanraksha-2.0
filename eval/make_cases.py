"""Generate the scripted case set (eval/cases/cases.jsonl).

Ground truth is written from the rule file (SRC3 danger signs) BEFORE any model runs:
  any danger sign present            -> REFER_NOW
  all six explicitly absent          -> MONITOR
  otherwise (some not mentioned)     -> INSUFFICIENT_INFO
These are templated cases for a prototype evaluation. Hand-written and volunteer-spoken
cases should be ADDED to cases.jsonl (plan.md section 7); a second person should
spot-check the Hindi phrasing. Every 4th original case is marked held_out and must not
be used for tuning the lexicon. The unpunctuated and continuing cases are all dev.
"""
from __future__ import annotations

import json
from pathlib import Path

SIGNS = ["vaginal_bleeding", "fever", "convulsions", "severe_abdominal_pain", "leg_swelling",
         "generalised_weakness_breathlessness"]

POS = {
    "vaginal_bleeding": ["खून आ रहा है", "योनि से ब्लीडिंग हो रही है", "bleeding हो रही है",
                         "उसे रक्तस्राव हो रहा है", "there is vaginal bleeding"],
    "fever": ["बुखार है", "उसे तेज बुखार आ रहा है", "bukhar hai", "fever है", "she has fever"],
    "convulsions": ["दौरे पड़ रहे हैं", "झटके आ रहे हैं", "convulsions हो रहे हैं", "उसे दौरा पड़ा",
                    "she had fits"],
    "severe_abdominal_pain": ["पेट में तेज दर्द है", "पेट में बहुत दर्द हो रहा है",
                              "pet mein tez dard hai", "severe abdominal pain है",
                              "पेट में बहुत ज्यादा दर्द है"],
    "leg_swelling": ["पैरों में बहुत सूजन है", "पैर सूजे हुए हैं", "legs swelling है",
                     "पैरों में सूजन आ गई है", "pairon mein sujan hai"],
    "generalised_weakness_breathlessness": ["बहुत कमजोरी है", "सांस फूल रही है",
                                            "साँस लेने में तकलीफ है", "बहुत थकान और कमजोरी है",
                                            "she is breathless"],
}
NEG = {
    "vaginal_bleeding": ["खून नहीं आ रहा", "ब्लीडिंग नहीं हो रही", "no bleeding"],
    "fever": ["बुखार नहीं है", "bukhar nahi hai", "no fever"],
    "convulsions": ["दौरे नहीं पड़ रहे", "झटके नहीं आ रहे", "no convulsions"],
    "severe_abdominal_pain": ["पेट में दर्द नहीं है", "pet mein dard nahi hai", "no abdominal pain"],
    "leg_swelling": ["पैरों में सूजन नहीं है", "sujan nahi hai", "no swelling"],
    "generalised_weakness_breathlessness": ["कमजोरी नहीं है", "सांस फूलने की दिक्कत नहीं है",
                                            "no breathlessness"],
}
NUMBERS = [
    ("चौंतीस हफ्ते की गर्भवती है", {"weeks": 34}),
    ("34 weeks pregnant", {"weeks": 34}),
    ("अट्ठाईस हफ्ते हो गए", {"weeks": 28}),
    ("बीपी एक सौ चालीस बटा नब्बे है", {"bp": [140, 90]}),
    ("ब्लड प्रेशर १३०/८५ है", {"bp": [130, 85]}),
    ("BP 150/100 आया", {"bp": [150, 100]}),
    ("एक सौ बीस बटा अस्सी, तीस हफ्ते", {"bp": [120, 80], "weeks": 30}),
    ("बारह हफ्ते, बुखार नहीं है", {"weeks": 12, "symptoms": {"fever": "absent"}}),
    ("thirty four weeks and bleeding hai", {"weeks": 34, "symptoms": {"vaginal_bleeding": "present"}}),
    ("डेढ़ सौ बटा सौ ब्लड प्रेशर है", {"bp": [150, 100]}),
]

CONTINUING = [  # a negated verb that means the symptom is still there
    ("खून बंद नहीं हो रहा", "vaginal_bleeding"), ("bleeding is not stopping", "vaginal_bleeding"),
    ("बुखार उतर नहीं रहा", "fever"), ("bukhar kam nahi ho raha", "fever"),
    ("पेट में दर्द सहन नहीं हो रहा", "severe_abdominal_pain"),
    ("पैरों की सूजन कम नहीं हो रही", "leg_swelling"),
]


def decide(sym: dict[str, str]) -> str:
    if any(v == "present" for v in sym.values()):
        return "REFER_NOW"
    if all(sym.get(s) == "absent" for s in SIGNS):
        return "MONITOR"
    return "INSUFFICIENT_INFO"


def main() -> None:
    cases: list[dict] = []

    def add(kind: str, text: str, sym: dict[str, str], weeks=None, bp=None) -> None:
        cases.append({"id": f"c{len(cases) + 1:03d}", "kind": kind, "text": text,
                      "expected": {"symptoms": sym, "weeks": weeks, "bp": bp,
                                   "decision": decide(sym)}})

    for s in SIGNS:                                   # single positives
        for ph in POS[s][:4]:
            add("positive", ph, {s: "present"})
    for s in SIGNS:                                   # negation torture set
        for ph in NEG[s]:
            add("negation", ph, {s: "absent"})
    for i in range(6):                                # all explicitly absent
        sep = [", ", "। ", ", "][i % 3]
        add("all_absent", sep.join(NEG[s][i % 3] for s in SIGNS), {s: "absent" for s in SIGNS})
    for i, s in enumerate(SIGNS):                     # one present, others negated
        for j in range(2):
            parts = [POS[s][(i + j) % 4]] + [NEG[o][(i + j) % 3] for o in SIGNS if o != s]
            sym = {o: "absent" for o in SIGNS}
            sym[s] = "present"
            add("mixed", ", ".join(parts), sym)
    for i in range(0, 6, 2):                          # two signs present
        a, b = SIGNS[i], SIGNS[i + 1]
        add("two_present", f"{POS[a][0]} और {POS[b][0]}", {a: "present", b: "present"})
    HARD = [  # trickier phrasing: negation + contrast, reordered words, noise, mixed scripts
        ("बुखार तो नहीं है पर पैरों में सूजन है", {"fever": "absent", "leg_swelling": "present"}),
        ("खून नहीं आ रहा लेकिन दौरा पड़ा था", {"vaginal_bleeding": "absent", "convulsions": "present"}),
        ("दर्द नहीं है, मगर खून आ रहा है", {"vaginal_bleeding": "present"}),
        ("हाँ जी, वो बोल रही थी कि पेट में बहुत तेज दर्द है", {"severe_abdominal_pain": "present"}),
        ("देखिए बुखार वुखार कुछ नहीं है", {"fever": "absent"}),
        ("साँस की कोई दिक्कत नहीं है", {"generalised_weakness_breathlessness": "absent"}),
        ("उसको चक्कर और धुंधला दिखाई दे रहा है", {}),  # not in the six confirmed signs: must NOT fire
        ("ब्लीडिंग हो रही hai aur bukhar bhi hai", {"vaginal_bleeding": "present", "fever": "present"}),
    ]
    for text, sym in HARD:
        add("hard", text, sym)
    for text, e in NUMBERS:                           # numbers (+ optional symptoms)
        sym = e.get("symptoms", {})
        add("numbers", text, sym, weeks=e.get("weeks"), bp=e.get("bp"))

    for i, c in enumerate(cases):
        c["split"] = "held_out" if i % 4 == 3 else "dev"

    # Written together with the D-017 fix, so they are dev cases, never held-out evidence.
    first_dev_only = len(cases)
    for i, s in enumerate(SIGNS):                     # no punctuation, as ASR often returns
        for j, o in enumerate(x for x in SIGNS if x != s):
            pos, neg = POS[s][(i + j) % 5], NEG[o][(i + j) % 3]
            text = f"{pos} {neg}" if j % 2 else f"{neg} {pos}"
            add("unpunctuated", text, {s: "present", o: "absent"})
        others = [NEG[o][0] for o in SIGNS if o != s]
        add("unpunctuated", " ".join(others[:i] + [POS[s][0]] + others[i:]),
            {o: "present" if o == s else "absent" for o in SIGNS})
    add("unpunctuated", " ".join(NEG[s][0] for s in SIGNS), {s: "absent" for s in SIGNS})
    for text, sign in CONTINUING:
        add("continuing", text, {sign: "present"})
    for c in cases[first_dev_only:]:
        c["split"] = "dev"
    out = Path(__file__).parent / "cases" / "cases.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n",
                   encoding="utf-8")
    print(f"wrote {len(cases)} cases -> {out}")


if __name__ == "__main__":
    main()
