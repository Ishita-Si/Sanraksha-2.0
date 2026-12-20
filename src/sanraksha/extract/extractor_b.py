"""Extractor B: LLM structured extraction behind a provider adapter.

The model is only asked to extract facts into a schema. It never decides risk, and its
output is validated; invalid output is retried once, then the caller falls back to A.
Works with any OpenAI-compatible /chat/completions endpoint (direct API now, your own
LLM gateway later: just change SANRAKSHA_LLM_BASE_URL).
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError, field_validator

from sanraksha.core.schemas import CaseFacts, FieldFact, State, SymptomFact, Uncertainty
from sanraksha.nlp.normalize import normalize


class LLMUnavailable(Exception):
    pass


Transport = Callable[[str, dict, dict, float], dict]


def _urllib_transport(url: str, headers: dict, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    timeout: float = 20.0

    @classmethod
    def from_env(cls) -> LLMConfig | None:
        url = os.environ.get("SANRAKSHA_LLM_BASE_URL")
        model = os.environ.get("SANRAKSHA_LLM_MODEL")
        if not url or not model:
            return None
        return cls(url.rstrip("/"), os.environ.get("SANRAKSHA_LLM_API_KEY", ""), model)


class _SymptomOut(BaseModel):
    name: str
    state: str
    evidence: str = ""

    @field_validator("state")
    @classmethod
    def _ok(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {s.value for s in State}:
            raise ValueError(f"bad state {v!r}")
        return v


class _Out(BaseModel):
    gestational_weeks: float | None = None
    bp_systolic: float | None = None
    bp_diastolic: float | None = None
    symptoms: list[_SymptomOut] = []


SYSTEM_PROMPT = """You extract facts from a short Hindi/Hinglish/English note spoken by a health worker.
Return ONLY a JSON object, no prose, no markdown. You must NOT give advice, risk levels or diagnoses.
Schema:
{"gestational_weeks": number|null, "bp_systolic": number|null, "bp_diastolic": number|null,
 "symptoms": [{"name": <one of the allowed names>, "state": "present"|"absent"|"unknown",
               "evidence": <exact words copied from the note>}]}
Rules: use "absent" only if the note explicitly says the symptom is not there. If the symptom is
not mentioned, use "unknown" (or omit it). Copy evidence verbatim from the note. Never guess numbers."""


class ExtractorB:
    name = "extractor_b"

    def __init__(self, config: LLMConfig, symptom_names: list[str],
                 transport: Transport = _urllib_transport):
        self.config = config
        self.symptom_names = symptom_names
        self.transport = transport

    def _call(self, text: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        payload = {
            "model": self.config.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content":
                    f"Allowed symptom names: {', '.join(self.symptom_names)}\nNote: {text}"},
            ],
        }
        try:
            data = self.transport(f"{self.config.base_url}/chat/completions", headers, payload,
                                  self.config.timeout)
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            raise LLMUnavailable(str(e)) from e

    @staticmethod
    def _parse(raw: str) -> _Out:
        raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        return _Out.model_validate(json.loads(raw))

    def extract(self, text: str) -> CaseFacts:
        norm = normalize(text)
        out: _Out | None = None
        last_err = ""
        for _ in range(2):  # one retry on invalid output
            raw = self._call(text)
            try:
                out = self._parse(raw)
                break
            except (ValueError, ValidationError) as e:
                last_err = str(e)
        if out is None:
            raise LLMUnavailable(f"invalid output after retry: {last_err}")

        facts = CaseFacts()
        hay = (text + " " + norm).lower()
        if out.gestational_weeks is not None and 1 <= out.gestational_weeks <= 45:
            facts.gestational_weeks = FieldFact(value=out.gestational_weeks, source=self.name)
        for key in ("bp_systolic", "bp_diastolic"):
            v = getattr(out, key)
            if v is not None and 20 <= v <= 300:
                facts.vitals[key] = FieldFact(value=v, source=self.name)
        for s in out.symptoms:
            if s.name not in self.symptom_names:
                continue
            state = State(s.state)
            grounded = bool(s.evidence) and s.evidence.lower() in hay
            if state == State.ABSENT and not grounded:
                # An "absent" claim with no verbatim support is not trusted.
                facts.uncertainty.append(Uncertainty(
                    field=s.name, note="extractor_b said absent without grounded evidence"))
                state = State.UNKNOWN
            facts.symptoms.append(SymptomFact(
                name=s.name, state=state, evidence=s.evidence or None, source=self.name))
        return facts
