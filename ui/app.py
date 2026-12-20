"""Streamlit UI. Run: streamlit run ui/app.py (or double-click start.bat on Windows).

The UI collects facts and shows results. It never decides: every result, including the one after
the worker answers the checklist, comes from Pipeline.assess_facts (the rule engine).
"""
from __future__ import annotations

import logging
import os

import streamlit as st

from sanraksha.asr.engine import (
    ASRUnavailable,
    AudioTooLong,
    AudioUnreadable,
    FasterWhisperEngine,
)
from sanraksha.core.schemas import Decision, Localized, State
from sanraksha.extract.extractor_b import LLMConfig
from sanraksha.pipeline import Pipeline, PipelineResult, apply_answers, load_rules
from sanraksha.render import templates as T
from sanraksha.rules.evaluator import symptom_names

log = logging.getLogger("sanraksha.ui")

# Interface wording only. Medical wording lives in render/templates.py and the rule files.
UI = {
    "tagline": Localized(hi="गर्भावस्था के खतरे के संकेतों की जांच", en="Pregnancy danger-sign check"),
    "privacy": Localized(
        hi="नाम, फोन नंबर या आईडी न बोलें, न लिखें। यह प्रोटोटाइप है: केवल काल्पनिक मामले इस्तेमाल करें।",
        en="Do not say or type names, phone numbers or IDs. This is a prototype: use invented cases only."),
    "step1": Localized(hi="1. बताएं क्या हो रहा है", en="1. Describe what is happening"),
    "record": Localized(hi="हिंदी में बोलकर रिकॉर्ड करें (60 सेकंड तक)", en="Record in Hindi (up to 60 seconds)"),
    "upload": Localized(hi="या ऑडियो फ़ाइल चुनें", en="Or choose an audio file"),
    "examples": Localized(hi="उदाहरण देखें", en="Try an example"),
    "text": Localized(hi="जो कहा गया (गलत हो तो सुधारें)", en="What was said (correct it if needed)"),
    "placeholder": Localized(hi="जैसे: बुखार नहीं है, पैरों में सूजन है", en="For example: bukhar nahi hai, pairon mein sujan hai"),
    "check": Localized(hi="जांचें", en="Check"),
    "new": Localized(hi="नई जांच", en="New check"),
    "transcribing": Localized(hi="आवाज़ को लिखा जा रहा है। पहली बार ज्यादा समय लगता है।",
                              en="Writing down the recording. The first time takes longer."),
    "review": Localized(hi="पढ़कर देखें कि यह सही लिखा है, फिर “जांचें” दबाएं।",
                        en="Read this and fix any mistakes, then press Check."),
    "no_asr": Localized(hi="इस कंप्यूटर पर आवाज़ की सुविधा नहीं है। नीचे लिखकर जांचें।",
                        en="Voice input is not installed on this computer. Type below instead."),
    "too_long": Localized(hi="रिकॉर्डिंग 60 सेकंड से लंबी है। छोटी रिकॉर्डिंग करें।",
                          en="The recording is longer than 60 seconds. Please make a shorter one."),
    "bad_audio": Localized(hi="यह ऑडियो नहीं चल पाया। दोबारा रिकॉर्ड करें या नीचे लिखें।",
                           en="This audio could not be used. Record again or type below."),
    "asr_failed": Localized(
        hi="आवाज़ की सुविधा शुरू नहीं हो पाई। पहली बार इंटरनेट चाहिए। अभी नीचे लिखकर जांचें।",
        en="Voice input could not start. It needs internet the first time. Type below for now."),
    "step2": Localized(hi="2. नतीजा", en="2. Result"),
    "step3": Localized(hi="3. हर संकेत की पुष्टि करें", en="3. Confirm each sign"),
    "confirm_help": Localized(hi="गलत हो तो बदलें और बाकी सवाल पूछें। नतीजा तुरंत बदल जाएगा।",
                              en="Correct anything wrong and ask about the rest. The result updates at once."),
    "heard": Localized(hi="सुना गया", en="Heard"),
    "source": Localized(hi="स्रोत", en="Source"),
    "unanswered": Localized(hi="बाकी सवाल", en="Still to ask"),
    "download": Localized(hi="सारांश डाउनलोड करें", en="Download summary"),
    "summary": Localized(hi="पूरा सारांश", en="Full summary"),
    "details": Localized(hi="तकनीकी जानकारी", en="Technical details"),
    "about": Localized(hi="इस टूल के बारे में", en="About this tool"),
    "unreviewed": Localized(hi="नियमों की समीक्षा अभी किसी स्वास्थ्य विशेषज्ञ ने नहीं की है।",
                            en="The rules have not yet been reviewed by a health professional."),
    "llm": Localized(hi="AI मॉडल से भी जांचें", en="Also use an AI model"),
    "llm_notice": Localized(hi="चालू होने पर लिखा हुआ पाठ इंटरनेट पर AI सेवा को भेजा जाता है।",
                            en="When on, the text is sent over the internet to an AI service."),
}
ANSWER = {
    State.PRESENT: Localized(hi="हाँ", en="Yes"),
    State.ABSENT: Localized(hi="नहीं", en="No"),
    State.UNKNOWN: Localized(hi="पता नहीं", en="Don't know"),
}
EXAMPLES = [
    (Localized(hi="खून आना", en="Bleeding"), "खून आ रहा है बुखार नहीं है दौरे नहीं पड़ रहे"),
    (Localized(hi="कोई संकेत नहीं", en="No danger signs"),
     "खून नहीं आ रहा, बुखार नहीं है, दौरे नहीं पड़ रहे, पेट में दर्द नहीं है, "
     "पैरों में सूजन नहीं है, कमजोरी नहीं है"),
    (Localized(hi="अधूरी जानकारी", en="Incomplete information"), "चौंतीस हफ्ते की गर्भवती है, बुखार नहीं है"),
    (Localized(hi="हिंग्लिश", en="Hinglish"), "pet mein tez dard hai aur bukhar nahi hai"),
]

st.set_page_config(page_title="SanRaksha: pregnancy danger-sign check",
                   page_icon=":material/pregnant_woman:")

state = st.session_state
state.setdefault("lang", "hi")
state.setdefault("transcript", "")
state.setdefault("checked", None)     # facts and text from the last press of Check
state.setdefault("audio_round", 0)    # changing it empties the audio widgets
state.setdefault("audio_done", None)  # file_id of the recording already transcribed
state.setdefault("audio_note", None)  # (kind, key or Localized) shown under the audio inputs


def tr(text: Localized | str) -> str:
    return getattr(UI[text] if isinstance(text, str) else text, state.lang or "hi")


@st.cache_resource
def get_pipeline() -> Pipeline:
    return Pipeline(load_rules(), llm=LLMConfig.from_env())


@st.cache_resource(show_spinner=False)
def get_asr() -> FasterWhisperEngine:
    return FasterWhisperEngine(os.environ.get("SANRAKSHA_WHISPER_MODEL", "small"))


pipe = get_pipeline()
_known = set(symptom_names(pipe.ruleset))
SIGNS = list(dict.fromkeys(n for r in pipe.ruleset.rules for n in r.requires if n in _known))
# The question for each sign comes from the rule that requires it.
QUESTION = {name: r.follow_up for r in pipe.ruleset.rules for name in r.requires if r.follow_up}


def clear_result() -> None:
    """A result must never stay on screen next to text it was not made from."""
    state.checked = None


def use_example(text: str) -> None:
    state.transcript, state.audio_note = text, None
    clear_result()


def new_check() -> None:
    use_example("")
    state.audio_round += 1
    state.audio_done = None


def run_check() -> None:
    text = state.transcript.strip()
    if not text:
        state.audio_note = ("info", T.SILENCE)
        return
    facts, used = pipe.extract(text, use_llm=bool(state.get("use_llm")))
    state.checked = {"facts": facts, "text": text, "used": used}
    state.audio_note = None
    heard = {s.name: s.state for s in facts.symptoms}
    for name in SIGNS:
        state[f"sign_{name}"] = heard.get(name, State.UNKNOWN).value


def transcribe(data: bytes) -> None:
    clear_result()
    state.transcript = ""  # never leave older text beside a newer recording
    try:
        engine = get_asr()
        text, quality = Pipeline(pipe.ruleset, asr=engine).transcribe(data)
    except ASRUnavailable:
        state.audio_note = ("error", "no_asr")
    except AudioTooLong:
        state.audio_note = ("error", "too_long")
    except AudioUnreadable:
        state.audio_note = ("error", "bad_audio")
    except Exception as e:  # e.g. the model cannot be downloaded; keep typing available
        log.error("transcription failed: %s", type(e).__name__)  # never log content
        state.audio_note = ("error", "asr_failed")
    else:
        if quality == "silence":
            state.audio_note = ("warning", T.SILENCE)
            return
        state.transcript = text.text
        state.audio_note = ("warning", T.REPEAT) if quality != "ok" else ("success", "review")


def show_result(res: PipelineResult) -> None:
    a = res.assessment
    box, icon = {
        Decision.REFER_NOW: (st.error, ":material/emergency:"),
        Decision.REFER_SOON: (st.warning, ":material/schedule:"),
        Decision.MONITOR: (st.info, ":material/visibility:"),
        Decision.INSUFFICIENT_INFO: (st.warning, ":material/help:"),
    }[a.decision]
    signs = [T.SYMPTOM_LABEL[s.name] for s in res.facts.symptoms
             if s.state == State.PRESENT and s.name in T.SYMPTOM_LABEL]
    body = T.DECISION_NOTE.get(a.decision)
    box(tr(body) if body else ", ".join(map(tr, signs)),
        title=tr(T.DECISION_LABEL[a.decision]), icon=icon)
    for rule in a.fired_rules:
        st.markdown(f"- {tr(rule.rationale)}")
        st.caption(f"{tr('source')}: {rule.source.doc}, {tr(T.HEADINGS['page'])} {rule.source.page} "
                   f"({rule.id})")
    if a.fired_rules and a.missing_critical_fields:
        left = [tr(T.SYMPTOM_LABEL.get(f, Localized(hi=f, en=f))) for f in a.missing_critical_fields]
        st.caption(f"{tr('unanswered')}: {', '.join(left)}")
    if res.message:  # medicine or dose mentioned
        st.info(tr(res.message), icon=":material/medication:")
    if res.bp_not_assessed:
        st.warning(tr(T.BP_NOT_ASSESSED), icon=":material/blood_pressure:")


# ---------- sidebar ----------
with st.sidebar:
    st.segmented_control("भाषा / Language", ["hi", "en"], key="lang", required=True,
                         format_func={"hi": "हिन्दी", "en": "English"}.get)
    if pipe.extractor_b is not None:
        st.toggle(tr("llm"), key="use_llm", on_change=clear_result)
        st.caption(tr("llm_notice"))
    st.subheader(tr("about"))
    st.caption(tr("unreviewed"))
    for source in pipe.ruleset.sources.values():
        st.caption(f"{tr('source')}: [{source.title}]({source.url})")
    st.caption(f"Rules {pipe.ruleset.rules_version} ({len(pipe.ruleset.rules)})")

# ---------- header ----------
st.title("SanRaksha")
st.markdown(tr("tagline"))
st.warning(tr(T.DISCLAIMER), icon=":material/info:")
st.caption(tr("privacy"))

# ---------- 1. input ----------
st.subheader(tr("step1"))
with st.container(border=True):
    audio = st.audio_input(tr("record"), key=f"mic_{state.audio_round}")
    with st.expander(tr("upload"), icon=":material/upload:"):
        upload = st.file_uploader(tr("upload"), type=["wav", "mp3", "m4a"],
                                  key=f"file_{state.audio_round}", label_visibility="collapsed")
    # The newest of the two inputs wins; each recording is transcribed once.
    fresh = [f for f in (audio, upload) if f and f.file_id not in (state.audio_done or ())]
    if fresh:
        state.audio_done = tuple(f.file_id for f in (audio, upload) if f)
        with st.spinner(tr("transcribing")):
            transcribe(fresh[0].getvalue())
    if state.audio_note:
        kind, note = state.audio_note
        getattr(st, kind)(tr(note))

    st.text_area(tr("text"), key="transcript", height=110, placeholder=tr("placeholder"),
                 on_change=clear_result)
    with st.container(horizontal=True):
        st.button(tr("check"), key="check", type="primary", icon=":material/fact_check:",
                  on_click=run_check)
        st.button(tr("new"), key="new", icon=":material/restart_alt:", on_click=new_check)
    st.caption(tr("examples"))
    with st.container(horizontal=True):
        for i, (label, text) in enumerate(EXAMPLES):
            st.button(tr(label), key=f"example_{i}",
                      on_click=use_example, args=(text,))

# ---------- 2. result and 3. checklist ----------
if state.checked:
    st.subheader(tr("step2"))
    result_area = st.container()  # filled after the checklist is read

    st.subheader(tr("step3"))
    st.caption(f"{tr('confirm_help')} {tr(T.SCOPE)}")
    evidence = {s.name: s.evidence for s in state.checked["facts"].symptoms}
    answers: dict[str, State] = {}
    choices = {s.value: tr(label) for s, label in ANSWER.items()}
    with st.container(border=True):
        for name in SIGNS:
            label = QUESTION.get(name) or T.SYMPTOM_LABEL.get(name) or Localized(hi=name, en=name)
            picked = st.segmented_control(
                tr(label), list(choices), key=f"sign_{name}", required=True,
                format_func=choices.get)
            answers[name] = State(picked) if picked else State.UNKNOWN
            if evidence.get(name):
                st.caption(f"{tr('heard')}: “{evidence[name]}”")

    res = pipe.assess_facts(apply_answers(state.checked["facts"], answers),
                            state.checked["text"], state.checked["used"])
    summary = getattr(res.summary, state.lang or "hi")
    with result_area:
        show_result(res)

    with st.expander(tr("summary"), icon=":material/description:"):
        st.markdown(summary)
    st.download_button(tr("download"), summary.replace("**", "").replace("_", ""),
                       file_name="sanraksha-summary.txt", icon=":material/download:",
                       on_click="ignore")
    with st.expander(tr("details"), icon=":material/code:"):
        st.json({**res.assessment.model_dump(mode="json"), "extractors_used": res.extractors_used,
                 "normalised_text": res.normalised})
