import pytest

from sanraksha.core.schemas import CaseFacts, FieldFact, State, SymptomFact
from sanraksha.extract.extractor_a import ExtractorA
from sanraksha.extract.merger import merge
from sanraksha.nlp.normalize import normalize


@pytest.mark.parametrize("text,expected", [
    ("एक सौ चालीस बटा नब्बे", "140/90"),
    ("ब्लड प्रेशर १४०/९० है", "ब्लड प्रेशर 140/90 है"),
    ("चौंतीस हफ्ते", "34 हफ्ते"),
    ("डेढ़ सौ बटा सौ", "150/100"),
    ("thirty four weeks", "34 weeks"),
    ("एक सौ बीस बटा अस्सी", "120/80"),
])
def test_normalize(text, expected):
    assert normalize(text) == expected


def test_normalize_idempotent():
    t = "एक सौ चालीस बटा नब्बे, चौंतीस हफ्ते। bukhaar nahin hai"
    assert normalize(normalize(t)) == normalize(t)


def sym(text):
    return {s.name: s.state for s in ExtractorA().extract(text).symptoms}


@pytest.mark.parametrize("text,name,state", [
    ("बुखार नहीं है", "fever", State.ABSENT),
    ("bukhar nahi hai", "fever", State.ABSENT),
    ("no bleeding", "vaginal_bleeding", State.ABSENT),
    ("खून आ रहा है", "vaginal_bleeding", State.PRESENT),
    ("बुखार है ना", "fever", State.PRESENT),  # "ना" must not negate
    ("बुखार नहीं है, खून आ रहा है", "vaginal_bleeding", State.PRESENT),
    ("बुखार तो नहीं है पर पैरों में सूजन है", "leg_swelling", State.PRESENT),  # regression
    ("बुखार तो नहीं है पर पैरों में सूजन है", "fever", State.ABSENT),
    ("बुखार या दौरा नहीं है", "convulsions", State.ABSENT),
    ("pet mein tez dard hai", "severe_abdominal_pain", State.PRESENT),
])
def test_symptom_states(text, name, state):
    assert sym(text)[name] == state


def test_present_beats_absent_across_clauses():
    assert sym("खून नहीं आ रहा। खून आ रहा है")["vaginal_bleeding"] == State.PRESENT


def test_numbers_extracted():
    f = ExtractorA().extract("बीपी एक सौ चालीस बटा नब्बे, चौंतीस हफ्ते")
    assert f.gestational_weeks.value == 34
    assert (f.vitals["bp_systolic"].value, f.vitals["bp_diastolic"].value) == (140, 90)


def test_unmentioned_stays_unknown():
    assert sym("बुखार नहीं है").get("convulsions") is None


def test_merger_union_flags_disagreement():
    a = CaseFacts(symptoms=[SymptomFact(name="fever", state=State.ABSENT)])
    b = CaseFacts(symptoms=[SymptomFact(name="fever", state=State.PRESENT)],
                  gestational_weeks=FieldFact(value=30))
    m = merge(a, b)
    assert {s.name: s.state for s in m.symptoms}["fever"] == State.PRESENT
    assert any(u.field == "fever" for u in m.uncertainty)
    assert m.gestational_weeks.value == 30


# ---- negation scope (plan.md B1-B3): ASR output often has no punctuation ----
P, A = State.PRESENT, State.ABSENT


@pytest.mark.parametrize("text,expected", [
    # B1: one negation must not spread to another symptom
    ("बुखार नहीं है खून आ रहा है", {"fever": A, "vaginal_bleeding": P}),
    ("खून आ रहा है बुखार नहीं है", {"fever": A, "vaginal_bleeding": P}),
    ("bukhar nahi hai khoon aa raha hai", {"fever": A, "vaginal_bleeding": P}),
    ("khoon aa raha hai bukhar nahi hai", {"fever": A, "vaginal_bleeding": P}),
    ("no fever she has bleeding", {"fever": A, "vaginal_bleeding": P}),
    ("bleeding hai no fever", {"fever": A, "vaginal_bleeding": P}),
    ("पेट में तेज दर्द है दौरे नहीं पड़ रहे", {"severe_abdominal_pain": P, "convulsions": A}),
    ("दौरा पड़ा बुखार नहीं है", {"convulsions": P, "fever": A}),
    ("बुखार नहीं खून आ रहा है", {"fever": A, "vaginal_bleeding": P}),
    ("बुखार नहीं है दौरे नहीं पड़ रहे सूजन है", {"fever": A, "convulsions": A, "leg_swelling": P}),
    # a negation may still cover an explicit list
    ("बुखार या दौरा नहीं है", {"fever": A, "convulsions": A}),
    ("बुखार और सूजन नहीं है", {"fever": P, "leg_swelling": A}),  # ambiguous: stay recall-first
    ("no fever or bleeding", {"fever": A, "vaginal_bleeding": A}),
    ("खून नहीं आ रहा बुखार नहीं है", {"vaginal_bleeding": A, "fever": A}),
    # B2: "not stopping / not coming down / unbearable" means the symptom continues
    ("खून बंद नहीं हो रहा", {"vaginal_bleeding": P}),
    ("खून रुक नहीं रहा है", {"vaginal_bleeding": P}),
    ("khoon band nahi ho raha", {"vaginal_bleeding": P}),
    ("bleeding is not stopping", {"vaginal_bleeding": P}),
    ("बुखार उतर नहीं रहा", {"fever": P}),
    ("बुखार कम नहीं हो रहा", {"fever": P}),
    ("पेट में दर्द सहन नहीं हो रहा", {"severe_abdominal_pain": P}),
    ("बुखार ठीक नहीं हुआ", {"fever": P}),
    ("सूजन नहीं उतर रही", {"leg_swelling": P}),
    ("खून नहीं रुक रहा", {"vaginal_bleeding": P}),
    # B3: "पर" meaning "on"
    ("पेट पर दर्द है", {"severe_abdominal_pain": P}),
    ("पैरों पर सूजन नहीं है", {"leg_swelling": A}),
])
def test_negation_scope(text, expected):
    assert sym(text) == expected


@pytest.mark.parametrize("text,name,state", [
    # words the extractor does not know must break the link, not hide the symptom
    ("खून आ रहा है चक्कर नहीं है", "vaginal_bleeding", P),
    ("खून ज्यादा नहीं है", "vaginal_bleeding", P),
    ("no improvement in fever", "fever", P),
    ("she is not eating has fever", "fever", P),
    ("bleeding is not normal", "vaginal_bleeding", P),
    ("पेट और कमर में दर्द है", "severe_abdominal_pain", P),
    # denied earlier, true now
    ("बुखार नहीं था अब है", "fever", P),
    ("पहले खून नहीं आ रहा था लेकिन अब आ रहा है", "vaginal_bleeding", P),
    # real denials
    ("दर्द नहीं है पेट में", "severe_abdominal_pain", A),
    ("there is no bleeding", "vaginal_bleeding", A),
    ("she does not have fever", "fever", A),
    ("she doesn't have fever", "fever", A),
    ("bleeding is not there", "vaginal_bleeding", A),
    ("न बुखार है न खून", "vaginal_bleeding", A),
    ("अब बुखार नहीं है", "fever", A),
    ("बुखार नहीं है अब ठीक है", "fever", A),
])
def test_negation_edge_cases(text, name, state):
    assert sym(text)[name] == state


def test_evidence_stops_at_the_next_symptom():
    facts = ExtractorA().extract("उसे तेज बुखार नहीं है खून आ रहा है")
    assert {s.name: s.evidence for s in facts.symptoms} == {
        "fever": "उसे तेज बुखार नहीं है", "vaginal_bleeding": "खून आ रहा है"}
