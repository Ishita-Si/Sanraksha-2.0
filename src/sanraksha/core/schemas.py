"""Data contracts shared by extractors, case builder, rule engine and renderer."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator


class State(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"


class Decision(str, Enum):
    REFER_NOW = "REFER_NOW"
    REFER_SOON = "REFER_SOON"
    MONITOR = "MONITOR"
    INSUFFICIENT_INFO = "INSUFFICIENT_INFO"


# Only these three can be a rule's severity. Higher number = more urgent.
SEVERITY_RANK = {Decision.MONITOR: 1, Decision.REFER_SOON: 2, Decision.REFER_NOW: 3}


class Localized(BaseModel):
    hi: str
    en: str


class FieldFact(BaseModel):
    """A numeric fact (weeks, BP). Unknown unless a value was actually extracted."""

    value: float | None = None
    state: State = State.UNKNOWN
    evidence: str | None = None
    source: str | None = None

    @model_validator(mode="after")
    def _state_follows_value(self) -> FieldFact:
        self.state = State.UNKNOWN if self.value is None else State.PRESENT
        return self


class SymptomFact(BaseModel):
    name: str
    state: State = State.UNKNOWN
    evidence: str | None = None
    source: str | None = None


class Uncertainty(BaseModel):
    field: str
    note: str


class CaseFacts(BaseModel):
    """Extractor output (architecture.md section 4)."""

    gestational_weeks: FieldFact = Field(default_factory=FieldFact)
    vitals: dict[str, FieldFact] = Field(default_factory=dict)
    symptoms: list[SymptomFact] = Field(default_factory=list)
    uncertainty: list[Uncertainty] = Field(default_factory=list)


class RuleSource(BaseModel):
    doc: str
    page: str


class FiredRule(BaseModel):
    id: str
    name: str
    severity: Decision
    evidence: list[str]
    source: RuleSource
    rationale: Localized


class Assessment(BaseModel):
    decision: Decision
    fired_rules: list[FiredRule] = Field(default_factory=list)
    missing_critical_fields: list[str] = Field(default_factory=list)
    follow_up_questions: list[Localized] = Field(default_factory=list)
    uncertainty: list[Uncertainty] = Field(default_factory=list)
    rules_version: str
    disclaimer: str = "decision_support_not_diagnosis"
