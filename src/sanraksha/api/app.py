"""FastAPI app. Run: uvicorn sanraksha.api.app:app --reload"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from sanraksha.asr.engine import ASRUnavailable, AudioTooLong, AudioUnreadable, FasterWhisperEngine
from sanraksha.core.schemas import CaseFacts
from sanraksha.extract.extractor_b import LLMConfig
from sanraksha.pipeline import Pipeline, PipelineResult, load_rules

MAX_UPLOAD_BYTES = int(os.environ.get("SANRAKSHA_MAX_UPLOAD_BYTES", 5_000_000))
RATE_LIMIT = int(os.environ.get("SANRAKSHA_RATE_LIMIT_PER_MIN", 30))
_hits: dict[str, deque] = defaultdict(deque)


class TextIn(BaseModel):
    text: str
    extractor: str = "auto"  # a | b | auto (union when an LLM is configured)


class AssessIn(BaseModel):
    text: str | None = None
    facts: CaseFacts | None = None
    extractor: str = "auto"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Invalid or empty rule set => RuleLoadError => the app refuses to start.
    ruleset = load_rules()
    app.state.ruleset = ruleset
    app.state.asr = None  # loaded lazily on first audio request
    app.state.pipeline = Pipeline(ruleset, asr=None, llm=LLMConfig.from_env())
    yield


app = FastAPI(title="SanRaksha 2.0", version="0.1.0", lifespan=lifespan)


def _limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(429, "rate limit exceeded; try again in a minute")
    q.append(now)


def _pipeline(request: Request, need_asr: bool = False) -> Pipeline:
    p: Pipeline = request.app.state.pipeline
    if need_asr and p.asr is None:
        try:
            p.asr = FasterWhisperEngine(os.environ.get("SANRAKSHA_WHISPER_MODEL", "small"))
        except ASRUnavailable as e:
            raise HTTPException(503, str(e)) from e
    return p


async def _read_audio(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"file too large (limit {MAX_UPLOAD_BYTES} bytes)")
    if not data:
        raise HTTPException(400, "empty upload")
    return data


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/rules/version")
def rules_version(request: Request):
    rs = request.app.state.ruleset
    return {"rules_version": rs.rules_version, "rule_count": len(rs.rules),
            "sources": [s.model_dump() for s in rs.sources.values()]}


@app.post("/extract")
def extract(body: TextIn, request: Request):
    _limit(request)
    p = _pipeline(request)
    if body.extractor == "a":
        facts, used = p.extractor_a.extract(body.text), ["extractor_a"]
    else:
        facts, used = p.extract(body.text, use_llm=body.extractor in ("b", "auto"))
    return {"facts": facts, "extractors_used": used}


@app.post("/assess", response_model=PipelineResult)
def assess(body: AssessIn, request: Request):
    _limit(request)
    p = _pipeline(request)
    if body.facts is not None:
        return p.assess_facts(body.facts, body.text or "")
    if body.text is None:
        raise HTTPException(422, "provide 'text' or 'facts'")
    return p.assess_text(body.text, use_llm=body.extractor != "a")


@app.post("/transcribe")
async def transcribe(request: Request, file: UploadFile = File(...)):
    _limit(request)
    p = _pipeline(request, need_asr=True)
    audio = await _read_audio(file)
    try:
        t, q = p.transcribe(audio)
    except AudioTooLong as e:
        raise HTTPException(413, str(e)) from e
    except AudioUnreadable as e:
        raise HTTPException(400, str(e)) from e
    return {"transcript": t.text, "quality": q, "duration": t.duration,
            "segments": [s.__dict__ for s in t.segments]}


@app.post("/assess-audio", response_model=PipelineResult)
async def assess_audio(request: Request, file: UploadFile = File(...)):
    _limit(request)
    p = _pipeline(request, need_asr=True)
    audio = await _read_audio(file)
    try:
        return p.assess_audio(audio)
    except AudioTooLong as e:
        raise HTTPException(413, str(e)) from e
    except AudioUnreadable as e:
        raise HTTPException(400, str(e)) from e
