import json

import pytest
from fastapi.testclient import TestClient

from sanraksha.asr.engine import Segment, Transcript, quality
from sanraksha.core.schemas import Decision, State
from sanraksha.extract.extractor_b import ExtractorB, LLMConfig, LLMUnavailable
from sanraksha.pipeline import Pipeline, apply_answers, load_rules

ALL_NEG = ("खून नहीं आ रहा, बुखार नहीं है, दौरे नहीं पड़ रहे, पेट में दर्द नहीं है, "
           "पैरों में सूजन नहीं है, कमजोरी नहीं है")


@pytest.fixture(scope="module")
def pipe():
    return Pipeline(load_rules())


def test_all_signs_absent_is_monitor(pipe):
    assert pipe.assess_text(ALL_NEG).assessment.decision == Decision.MONITOR


def test_partial_info_is_never_all_clear(pipe):
    r = pipe.assess_text("बुखार नहीं है")
    assert r.assessment.decision == Decision.INSUFFICIENT_INFO
    assert r.assessment.follow_up_questions


def test_danger_sign_wins(pipe):
    r = pipe.assess_text("खून आ रहा है, बुखार नहीं है")
    assert r.assessment.decision == Decision.REFER_NOW
    assert r.assessment.fired_rules[0].source.page


def test_summary_has_disclaimer_both_languages(pipe):
    r = pipe.assess_text("बुखार है")
    assert "not a diagnosis" in r.summary.en and "निदान नहीं" in r.summary.hi


def test_out_of_scope_notice(pipe):
    r = pipe.assess_text("बुखार है, कौन सी दवा की खुराक दूँ")
    assert r.status == "out_of_scope_notice" and "doctor" in r.summary.en
    assert r.assessment.decision == Decision.REFER_NOW  # danger sign is still reported


def test_empty_input(pipe):
    assert pipe.assess_text("   ").status == "no_speech"


# ---- ASR gating (fake engine, no model download) ----
class FakeASR:
    def __init__(self, t): self.t = t
    def transcribe(self, audio): return self.t


def seg(text, lp=-0.3, ns=0.01):
    return Segment(text, 0, 1, lp, ns)


def test_asr_quality_states():
    assert quality(Transcript([seg("", ns=0.9)])) == "silence"
    assert quality(Transcript([seg("बुखार है", lp=-2.0)])) == "low_confidence"
    assert quality(Transcript([seg("बुखार है")])) == "ok"


def test_low_confidence_audio_not_assessed_until_confirmed():
    p = Pipeline(load_rules(), asr=FakeASR(Transcript([seg("बुखार है", lp=-2.0)])))
    r = p.assess_audio(b"x")
    assert r.status == "needs_confirmation" and r.assessment is None


def test_good_audio_is_assessed():
    p = Pipeline(load_rules(), asr=FakeASR(Transcript([seg("खून आ रहा है")])))
    assert p.assess_audio(b"x").assessment.decision == Decision.REFER_NOW


# ---- Extractor B with a fake transport ----
def fake_transport(content):
    def t(url, headers, payload, timeout):
        return {"choices": [{"message": {"content": content}}]}
    return t


CFG = LLMConfig("http://x", "k", "m")
NAMES = ["fever", "vaginal_bleeding"]


def test_extractor_b_valid_and_grounded():
    out = json.dumps({"symptoms": [{"name": "fever", "state": "present", "evidence": "बुखार है"}]})
    f = ExtractorB(CFG, NAMES, fake_transport(out)).extract("उसे बुखार है")
    assert f.symptoms[0].state.value == "present"


def test_extractor_b_ungrounded_absent_is_not_trusted():
    out = json.dumps({"symptoms": [{"name": "fever", "state": "absent", "evidence": "made up"}]})
    f = ExtractorB(CFG, NAMES, fake_transport(out)).extract("उसे बुखार है")
    assert f.symptoms[0].state.value == "unknown" and f.uncertainty


def test_extractor_b_invalid_json_raises_after_retry():
    with pytest.raises(LLMUnavailable):
        ExtractorB(CFG, NAMES, fake_transport("not json")).extract("x")


def test_pipeline_falls_back_to_a_when_llm_fails():
    p = Pipeline(load_rules(), llm=CFG, transport=fake_transport("garbage"))
    r = p.assess_text("खून आ रहा है")
    assert r.assessment.decision == Decision.REFER_NOW
    assert r.extractors_used == ["extractor_a"]
    assert any("unavailable" in u.note for u in r.assessment.uncertainty)


def test_union_never_lowers_danger_sign():
    out = json.dumps({"symptoms": [{"name": "vaginal_bleeding", "state": "absent",
                                    "evidence": "खून आ रहा है"}]})
    p = Pipeline(load_rules(), llm=CFG, transport=fake_transport(out))
    assert p.assess_text("खून आ रहा है").assessment.decision == Decision.REFER_NOW


# ---- API ----
@pytest.fixture(scope="module")
def client():
    from sanraksha.api.app import app
    with TestClient(app) as c:
        yield c


def test_health_and_rules_version(client):
    assert client.get("/health").json() == {"status": "ok"}
    v = client.get("/rules/version").json()
    assert v["rules_version"] == "0.1.0" and v["rule_count"] == 6


def test_assess_endpoint(client):
    r = client.post("/assess", json={"text": "दौरे पड़ रहे हैं"}).json()
    assert r["assessment"]["decision"] == "REFER_NOW"
    assert r["assessment"]["disclaimer"] == "decision_support_not_diagnosis"


def test_extract_endpoint(client):
    r = client.post("/extract", json={"text": "बुखार नहीं है", "extractor": "a"}).json()
    assert r["facts"]["symptoms"][0]["state"] == "absent"


def test_assess_requires_input(client):
    assert client.post("/assess", json={}).status_code == 422


def test_audio_endpoints_503_without_asr(client, monkeypatch):
    import sanraksha.api.app as appmod
    from sanraksha.asr.engine import ASRUnavailable

    def boom(*a, **k): raise ASRUnavailable("faster-whisper is not installed")
    monkeypatch.setattr(appmod, "FasterWhisperEngine", boom)
    client.app.state.pipeline.asr = None
    r = client.post("/assess-audio", files={"file": ("a.wav", b"123", "audio/wav")})
    assert r.status_code == 503


def test_invalid_rules_refuse_to_start(tmp_path, monkeypatch):
    import sanraksha.api.app as appmod
    from sanraksha.rules.loader import RuleLoadError
    (tmp_path / "bad.yaml").write_text("rules_version: 1\nrules: [{id: x}]\n")
    monkeypatch.setattr(appmod, "load_rules", lambda: __import__(
        "sanraksha.rules.loader", fromlist=["x"]).load_dir(tmp_path))
    with pytest.raises(RuleLoadError), TestClient(appmod.app):
        pass


# ---- plan.md B1: a spoken danger sign must never end as MONITOR ----
NEGATED = {"vaginal_bleeding": "खून नहीं आ रहा", "fever": "बुखार नहीं है", "convulsions": "दौरे नहीं पड़ रहे",
           "severe_abdominal_pain": "पेट में दर्द नहीं है", "leg_swelling": "पैरों में सूजन नहीं है",
           "generalised_weakness_breathlessness": "कमजोरी नहीं है"}
SPOKEN = {"vaginal_bleeding": "खून आ रहा है", "fever": "बुखार है", "convulsions": "दौरे पड़ रहे हैं",
          "severe_abdominal_pain": "पेट में तेज दर्द है", "leg_swelling": "पैरों में सूजन है",
          "generalised_weakness_breathlessness": "सांस फूल रही है"}


@pytest.mark.parametrize("sign", list(SPOKEN))
@pytest.mark.parametrize("position", range(6))
def test_unpunctuated_sign_among_denials_is_referred(pipe, sign, position):
    parts = [v for k, v in NEGATED.items() if k != sign]
    parts.insert(position, SPOKEN[sign])
    r = pipe.assess_text(" ".join(parts))
    assert r.assessment.decision == Decision.REFER_NOW
    assert [f.evidence for f in r.assessment.fired_rules] == [[f"{sign}: present"]]


def test_unpunctuated_all_denied_is_monitor(pipe):
    assert pipe.assess_text(" ".join(NEGATED.values())).assessment.decision == Decision.MONITOR


def test_worker_answers_go_through_the_rules_and_leave_a_trace(pipe):
    facts, _ = pipe.extract("बुखार है")
    changed = apply_answers(facts, {"fever": State.ABSENT, "convulsions": State.PRESENT})
    a = pipe.assess_facts(changed).assessment
    assert [r.name for r in a.fired_rules] == ["convulsions"]
    assert any(u.note == "worker changed present to absent" for u in a.uncertainty)
    assert facts.symptoms[0].state == State.PRESENT  # the original is untouched
    assert apply_answers(facts, {"fever": State.PRESENT}) == facts


def test_unassessed_blood_pressure_is_stated(pipe):
    r = pipe.assess_text("बीपी 120/80 है " + " ".join(NEGATED.values()))
    assert r.bp_not_assessed and "does not assess it" in r.summary.en
    assert not pipe.assess_text("बुखार है").bp_not_assessed


def test_installed_audio_decoder_works():
    """faster-whisper breaks with some `av` versions; the fake ASR engine cannot show that."""
    import io
    import wave
    audio = pytest.importorskip("faster_whisper.audio")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 8000)
    buf.seek(0)
    assert len(audio.decode_audio(buf, sampling_rate=16000)) == pytest.approx(16000, abs=200)
