"""End-to-end pipeline: transcript -> facts -> case -> assessment -> summary."""
from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel, Field

from sanraksha.asr.engine import ASREngine, Transcript, quality
from sanraksha.core.case import build_case
from sanraksha.core.schemas import (
    Assessment,
    CaseFacts,
    Localized,
    State,
    SymptomFact,
    Uncertainty,
)
from sanraksha.extract.extractor_a import ExtractorA
from sanraksha.extract.extractor_b import ExtractorB, LLMConfig, LLMUnavailable
from sanraksha.extract.merger import merge
from sanraksha.nlp.lexicon import SCOPE_COMPILED
from sanraksha.nlp.normalize import normalize
from sanraksha.render import templates as T
from sanraksha.render.summary import render_both
from sanraksha.rules.conditions import validate_condition
from sanraksha.rules.evaluator import evaluate, symptom_names
from sanraksha.rules.loader import RuleSet, load_dir

log = logging.getLogger("sanraksha")
RULES_DIR = Path(__file__).parent / "rules"


class PipelineResult(BaseModel):
    status: str  # ok | needs_confirmation | no_speech | out_of_scope_notice
    transcript: str = ""
    normalised: str = ""
    facts: CaseFacts | None = None
    assessment: Assessment | None = None
    summary: Localized | None = None
    message: Localized | None = None
    bp_not_assessed: bool = False  # a BP was heard but no rule uses it
    extractors_used: list[str] = Field(default_factory=list)
    asr_segments: list[dict] = Field(default_factory=list)


def load_rules(directory: Path = RULES_DIR) -> RuleSet:
    """Refuses to return a partial/invalid rule set (raises RuleLoadError)."""
    return load_dir(directory)


def apply_answers(facts: CaseFacts, answers: dict[str, State]) -> CaseFacts:
    """Replace extracted symptom states with the worker's own answers, keeping a trace.

    An answer equal to what was extracted keeps its original evidence and source.
    """
    out = facts.model_copy(deep=True)
    by_name = {s.name: s for s in out.symptoms}
    for name, state in answers.items():
        before = by_name[name].state if name in by_name else State.UNKNOWN
        if state == before:
            continue
        if before != State.UNKNOWN:
            out.uncertainty.append(Uncertainty(
                field=name, note=f"worker changed {before.value} to {state.value}"))
        by_name[name] = SymptomFact(name=name, state=state, source="worker")
    out.symptoms = list(by_name.values())
    return out


class Pipeline:
    def __init__(self, ruleset: RuleSet, asr: ASREngine | None = None,
                 llm: LLMConfig | None = None, transport=None):
        self.ruleset = ruleset
        self.asr = asr
        self._rule_fields = set().union(*(validate_condition(r.when)[0] for r in ruleset.rules))
        self.extractor_a = ExtractorA()
        self.extractor_b: ExtractorB | None = None
        if llm is not None:
            kw = {"transport": transport} if transport else {}
            self.extractor_b = ExtractorB(llm, symptom_names(ruleset), **kw)

    # ----- extraction -----
    def extract(self, text: str, use_llm: bool = True) -> tuple[CaseFacts, list[str]]:
        a = self.extractor_a.extract(text)
        used = ["extractor_a"]
        if use_llm and self.extractor_b is not None:
            try:
                b = self.extractor_b.extract(text)
                used.append("extractor_b")
                return merge(a, b), used
            except LLMUnavailable as e:
                log.warning("extractor_b unavailable: %s", type(e).__name__)
                a.uncertainty.append(Uncertainty(field="extractor_b", note="extractor_b_unavailable"))
        return a, used

    # ----- text -----
    def assess_text(self, text: str, use_llm: bool = True) -> PipelineResult:
        text = (text or "").strip()
        if not text:
            return PipelineResult(status="no_speech", message=T.SILENCE)
        facts, used = self.extract(text, use_llm)
        return self.assess_facts(facts, text, used)

    def assess_facts(self, facts: CaseFacts, transcript: str = "",
                     used: list[str] | None = None) -> PipelineResult:
        assessment = evaluate(build_case(facts), self.ruleset)
        oos = any(p.search(transcript) for p in SCOPE_COMPILED)
        bp_known = any(f.value is not None for f in facts.vitals.values())
        bp_not_assessed = bp_known and not self._rule_fields & {"bp_systolic", "bp_diastolic"}
        summary = render_both(assessment, facts, transcript, out_of_scope=oos,
                              bp_not_assessed=bp_not_assessed)
        log.info("decision=%s rules=%s", assessment.decision.value,
                 [r.id for r in assessment.fired_rules])  # ids only, never transcripts
        return PipelineResult(
            status="out_of_scope_notice" if oos else "ok", transcript=transcript,
            normalised=normalize(transcript), facts=facts, assessment=assessment,
            summary=summary, bp_not_assessed=bp_not_assessed, extractors_used=used or [],
            message=T.OUT_OF_SCOPE if oos else None)

    # ----- audio -----
    def transcribe(self, audio: bytes) -> tuple[Transcript, str]:
        if self.asr is None:
            raise RuntimeError("no ASR engine configured")
        t = self.asr.transcribe(audio)
        return t, quality(t)

    def assess_audio(self, audio: bytes, use_llm: bool = True) -> PipelineResult:
        t, q = self.transcribe(audio)
        segs = [s.__dict__ for s in t.segments]
        if q == "silence":
            return PipelineResult(status="no_speech", message=T.SILENCE, asr_segments=segs)
        if q == "low_confidence":
            # Do not assess until the worker confirms or edits the transcript.
            return PipelineResult(status="needs_confirmation", transcript=t.text,
                                  message=T.REPEAT, asr_segments=segs)
        res = self.assess_text(t.text, use_llm)
        res.asr_segments = segs
        return res
