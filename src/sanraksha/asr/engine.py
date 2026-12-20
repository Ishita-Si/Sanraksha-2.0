"""ASR behind an interface. Audio stays in memory (BytesIO); nothing is written to disk."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Protocol

# Thresholds are config values to tune in the evaluation (docs/evaluation.md).
LOW_LOGPROB = -1.0
NO_SPEECH = 0.6
MAX_SECONDS = 60.0

DOMAIN_PROMPT = (
    "गर्भवती महिला, खून आना, बुखार, दौरे, पेट में दर्द, पैरों में सूजन, कमजोरी, सांस फूलना, "
    "ब्लड प्रेशर, हफ्ते"
)


@dataclass
class Segment:
    text: str
    start: float
    end: float
    avg_logprob: float
    no_speech_prob: float


@dataclass
class Transcript:
    segments: list[Segment] = field(default_factory=list)
    duration: float = 0.0
    language: str | None = None

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments).strip()


class ASREngine(Protocol):
    def transcribe(self, audio: bytes) -> Transcript: ...


class ASRUnavailable(Exception):
    pass


class AudioTooLong(Exception):
    pass


class AudioUnreadable(Exception):
    pass


def quality(t: Transcript) -> str:
    """'silence' | 'low_confidence' | 'ok'."""
    if not t.text:
        return "silence"
    if all(s.no_speech_prob > NO_SPEECH for s in t.segments):
        return "silence"
    kept = [s for s in t.segments if s.no_speech_prob <= NO_SPEECH]
    if any(s.avg_logprob < LOW_LOGPROB for s in kept):
        return "low_confidence"
    return "ok"


class FasterWhisperEngine:
    """faster-whisper wrapper. Model size is a config value (tiny/base/small/...)."""

    def __init__(self, model_size: str = "small", device: str = "cpu",
                 compute_type: str = "int8", use_domain_prompt: bool = True):
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise ASRUnavailable(
                "faster-whisper is not installed. Run: pip install -e '.[asr]'") from e
        self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        self.use_domain_prompt = use_domain_prompt

    def transcribe(self, audio: bytes) -> Transcript:
        from av.error import FFmpegError  # ships with faster-whisper

        try:
            segments, info = self.model.transcribe(
                io.BytesIO(audio), language="hi", vad_filter=True, beam_size=5,
                initial_prompt=DOMAIN_PROMPT if self.use_domain_prompt else None,
            )
        except (FFmpegError, IndexError) as e:  # not audio, damaged, or no audio track
            raise AudioUnreadable("the file could not be read as audio") from e
        if info.duration > MAX_SECONDS:
            raise AudioTooLong(f"audio is {info.duration:.0f}s; limit is {MAX_SECONDS:.0f}s")
        segs = [Segment(s.text, s.start, s.end, s.avg_logprob, s.no_speech_prob) for s in segments]
        return Transcript(segs, info.duration, info.language)
