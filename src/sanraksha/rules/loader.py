"""Load and validate versioned YAML rule files. Invalid rule set => refuse to load."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from sanraksha.core.schemas import SEVERITY_RANK, Decision, Localized

from .conditions import validate_condition


class RuleLoadError(Exception):
    pass


class Source(BaseModel):
    id: str
    title: str
    url: str = ""


class SourceRef(BaseModel):
    ref: str
    page: str

    @field_validator("page", mode="before")
    @classmethod
    def _page_str(cls, v):
        return str(v)


class RuleTests(BaseModel):
    positive: list[str] = Field(min_length=1)
    negative: list[str] = Field(min_length=1)


class Rule(BaseModel):
    id: str
    name: str
    severity: Decision
    when: dict
    requires: list[str] = Field(default_factory=list)
    source: SourceRef
    rationale: Localized
    follow_up: Localized | None = None
    tests: RuleTests

    @field_validator("severity")
    @classmethod
    def _severity_ok(cls, v: Decision) -> Decision:
        if v not in SEVERITY_RANK:
            raise ValueError("severity must be REFER_NOW, REFER_SOON or MONITOR")
        return v

    @model_validator(mode="after")
    def _check(self) -> Rule:
        try:
            fields, symptoms = validate_condition(self.when)
        except ValueError as e:
            raise ValueError(f"rule {self.id}: bad 'when': {e}") from e
        # Without this an unknown sign could end as MONITOR (DECISIONS.md D-008).
        unlisted = sorted((fields | symptoms) - set(self.requires))
        if unlisted:
            raise ValueError(f"rule {self.id}: add {unlisted} to 'requires'")
        if not self.rationale.hi.strip() or not self.rationale.en.strip():
            raise ValueError(f"rule {self.id}: rationale needs both hi and en text")
        if not self.source.page.strip():
            raise ValueError(f"rule {self.id}: source page is required")
        return self


class RuleSet(BaseModel):
    rules_version: str
    sources: dict[str, Source]
    rules: list[Rule]

    @model_validator(mode="after")
    def _cross_check(self) -> RuleSet:
        ids = [r.id for r in self.rules]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate rule ids: {sorted(dupes)}")
        for r in self.rules:
            if r.source.ref not in self.sources:
                raise ValueError(f"rule {r.id}: unknown source ref {r.source.ref!r}")
        return self


def _parse(path: Path, allow_placeholders: bool) -> dict:
    text = path.read_text(encoding="utf-8")
    if not allow_placeholders and "<<" in text:
        raise RuleLoadError(
            f"{path.name}: contains unfilled <<placeholder>> values. "
            "Copy thresholds and page numbers from the cited guideline first."
        )
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise RuleLoadError(f"{path.name}: top level must be a mapping")
    return data


def load_ruleset(paths: list[Path], allow_placeholders: bool = False) -> RuleSet:
    """Merge one or more rule files (same rules_version) into a validated RuleSet."""
    if not paths:
        raise RuleLoadError("no rule files found; refusing to run with an empty rule set")
    version: str | None = None
    sources: dict[str, Source] = {}
    rules: list[dict] = []
    for p in paths:
        data = _parse(Path(p), allow_placeholders)
        v = str(data.get("rules_version", ""))
        if not v:
            raise RuleLoadError(f"{Path(p).name}: missing rules_version")
        if version is not None and v != version:
            raise RuleLoadError(f"rules_version mismatch across files ({version} vs {v})")
        version = v
        for s in data.get("sources", []) or []:
            src = Source(**s)
            sources[src.id] = src
        rules.extend(data.get("rules", []) or [])
    try:
        return RuleSet(rules_version=version or "", sources=sources, rules=rules)
    except Exception as e:  # pydantic ValidationError and friends
        raise RuleLoadError(str(e)) from e


def load_dir(directory: Path, allow_placeholders: bool = False) -> RuleSet:
    return load_ruleset(sorted(Path(directory).glob("*.yaml")), allow_placeholders)
