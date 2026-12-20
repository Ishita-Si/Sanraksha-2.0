import json
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from sanraksha.asr.engine import Segment, Transcript

ROOT = Path(__file__).parents[1]


ALL_DENIED = "खून नहीं आ रहा बुखार नहीं है दौरे नहीं पड़ रहे पेट में दर्द नहीं है सूजन नहीं है कमजोरी नहीं है"


@pytest.fixture
def app():
    at = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()
    assert not at.exception
    at.segmented_control(key="lang").set_value("en").run()
    return at


def check(at, text):
    at.text_area(key="transcript").set_value(text)
    at.button(key="check").click().run()
    assert not at.exception
    return at


def titles(at):
    return [e.proto.title for kind in (at.error, at.warning, at.info) for e in kind if e.proto.title]


def test_ui_refers_on_unpunctuated_danger_sign(app):
    check(app, "खून आ रहा है बुखार नहीं है")
    assert titles(app) == ["Refer now"]
    assert app.segmented_control(key="sign_vaginal_bleeding").value == "present"
    assert app.segmented_control(key="sign_fever").value == "absent"
    assert app.segmented_control(key="sign_convulsions").value == "unknown"


def test_ui_answers_update_the_result(app):
    check(app, "बुखार नहीं है")
    assert titles(app) == ["Information incomplete"]
    for c in list(app.segmented_control):
        if c.key.startswith("sign_"):
            app.segmented_control(key=c.key).set_value("absent")
    app.run()
    assert titles(app) == ["Monitor"]
    app.segmented_control(key="sign_convulsions").set_value("present").run()
    assert titles(app) == ["Refer now"]


def test_ui_editing_text_removes_the_old_result(app):
    check(app, ALL_DENIED)
    assert titles(app) == ["Monitor"]
    app.text_area(key="transcript").set_value("खून आ रहा है").run()
    assert titles(app) == []
    app.button(key="check").click().run()
    assert titles(app) == ["Refer now"]


def test_ui_new_check_clears_everything(app):
    check(app, "बुखार है")
    app.button(key="new").click().run()
    assert app.text_area(key="transcript").value == "" and titles(app) == []


def test_ui_empty_text_and_hindi(app):
    check(app, "  ")
    assert app.info and titles(app) == []
    app.segmented_control(key="lang").set_value("hi").run()
    check(app, "बुखार है")
    assert titles(app) == ["तुरंत रेफर करें"]


def test_ui_says_blood_pressure_is_not_assessed(app):
    check(app, "BP 120/80 " + ALL_DENIED)
    assert titles(app) == ["Monitor"]
    assert any("does not assess" in w.value for w in app.warning)


class FakeASR:
    def __init__(self, text, logprob):
        self.t = Transcript([Segment(text, 0, 1, logprob, 0.01)])

    def transcribe(self, audio):
        return self.t


@pytest.mark.parametrize("logprob", [-0.3, -2.0])
def test_ui_recording_is_shown_for_review_not_assessed(monkeypatch, logprob):
    import streamlit as st

    import sanraksha.asr.engine as engine
    st.cache_resource.clear()
    monkeypatch.setattr(engine, "FasterWhisperEngine", lambda *a, **k: FakeASR("खून आ रहा है", logprob))
    at = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()
    at.audio_input[0].upload("a.wav", b"x").run()
    assert not at.exception
    assert at.text_area(key="transcript").value == "खून आ रहा है" and titles(at) == []
    at.button(key="check").click().run()
    assert titles(at) == ["तुरंत रेफर करें"]
    st.cache_resource.clear()


def test_eval_cases_and_harness(tmp_path):
    cases = [json.loads(line) for line in
             (ROOT / "eval" / "cases" / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(cases) >= 60 and {c["split"] for c in cases} == {"dev", "held_out"}
    out = tmp_path / "e.md"
    r = subprocess.run([sys.executable, str(ROOT / "eval" / "run_eval.py"), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    report = out.read_text(encoding="utf-8")
    assert "Decision accuracy" in report
    misses = [x for x in report.splitlines() if x.startswith("Silent misses")]
    assert misses and all("**0**" in x for x in misses), misses  # fail CI on any silent miss
