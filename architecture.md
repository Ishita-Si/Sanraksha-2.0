# SanRaksha 2.0: Architecture

> **Status:** v0.2, updated 2026-12-21 · Companion docs: [`plan.md`](./plan.md) · [`DECISIONS.md`](./DECISIONS.md)
>
> This describes the code as it is now. Anything not built is marked **Planned**, and known defects are marked
> **Gap** with a pointer to the task in plan.md section 9.2.

## 1. Design principles

1. **Probabilistic parts extract; a deterministic part decides.** ASR and extraction can be wrong, so the risk decision comes only from an auditable rule engine.
2. **Fail toward referral.** Any triggered danger-sign rule overrides everything else. Missing critical information produces a follow-up question, never a guess.
3. **Every output is explainable.** Each recommendation lists the rules that fired, the evidence phrases, and the source document and page.
4. **Privacy by default.** No identifiers collected; audio processed in memory.
5. **Small, swappable parts.** ASR, extractor and LLM provider each sit behind an interface, so they can be compared in the evaluation harness.

## 2. System overview

```mermaid
flowchart LR
    A[ASHA worker<br/>speaks Hindi] --> B[Audio capture<br/>browser mic / upload]
    B --> C[ASR<br/>faster-whisper]
    C --> D[Text normaliser<br/>numbers, Devanagari, Hinglish]
    D --> E1[Extractor A<br/>lexicon + negation]
    D --> E2[Extractor B<br/>LLM structured output]
    E1 --> F[Merger<br/>union, flag disagreements]
    E2 --> F
    F --> G[Case builder<br/>validated schema]
    G --> H[Rule engine<br/>YAML rules + citations]
    H --> I[Assessment<br/>REFER_NOW / REFER_SOON /<br/>MONITOR / INSUFFICIENT_INFO]
    I --> J[Summary renderer<br/>Hindi + English templates]
    J --> K[UI or API response<br/>evidence + disclaimers]
    S[(Rule files<br/>versioned, sourced)] --> H
    L[(Eval harness<br/>scripted cases)] -.-> C
    L -.-> E1
    L -.-> E2
    L -.-> H
```

Everything from the normaliser to the renderer is wired together in one class, `Pipeline` (`pipeline.py`). The API, the UI
and the evaluation harness are three thin callers of it, so they cannot reach different decisions from the same facts.

## 3. Components

### 3.1 Audio capture
- Browser microphone or file upload (wav, mp3, m4a), decoded and resampled by faster-whisper.
- 60 s length limit (`MAX_SECONDS`). The API also caps uploads at 5 MB; the UI has the same cap, set in `.streamlit/config.toml`.

### 3.2 ASR (`asr/`)
- **Engine:** faster-whisper, behind an `ASREngine` interface returning segments with text, timestamps, `avg_logprob`, and `no_speech_prob`.
- **Model size** comes from `SANRAKSHA_WHISPER_MODEL` (default `small`); the final choice comes from the evaluation (O-2).
- **Domain hints:** an initial prompt of common pregnancy-related Hindi terms, on by default; its effect is unmeasured (O-4).
- **Confidence:** `quality()` returns `silence`, `low_confidence` or `ok`. One unclear segment makes the whole recording
  `low_confidence`, and the API then returns the transcript for confirmation instead of assessing it (D-014).
- The model loads on the first audio request, so that request is slow.

### 3.2b Text normaliser (`nlp/normalize.py`)
- Devanagari digits to ASCII, Hindi number words to numerals, common Hinglish spellings, spoken BP to `sys/dia`.
- Pure, idempotent functions with unit tests. Example: "एक सौ चालीस बटा नब्बे" → `140/90`.

### 3.3 Extraction (`extract/`)
Both extractors produce the same `CaseFacts` schema (section 4).

- **Extractor A (lexicon and negation):** symptom synonyms in Hindi, Hinglish and English; regexes for weeks and BP.
  Deterministic and fast, and the baseline. `nlp/negation.py` decides whether each mention is denied (D-017): a negation
  counts only if known filler words link it to the symptom, so it works without punctuation and unknown wording stays
  `present`. "ना" is deliberately not a negation (D-007). Across mentions, present beats absent.
  - Matching is broad on purpose: any swelling counts as `leg_swelling`, any mention of blood as `vaginal_bleeding`.
  - Pregnancy length is understood in weeks only, not months.
- **Extractor B (LLM, optional):** prompts with a JSON schema, validates the output with pydantic, retries once on invalid
  output, and is told not to judge risk. It may only use symptom names that appear in the rules. An `absent` claim needs
  evidence copied verbatim from the text, otherwise it becomes `unknown` (D-009). It is enabled by environment variables (D-015).
- **Merger:** a symptom is `present` if either extractor says present (recall-first for danger signs). Disagreements are recorded in `uncertainty[]` and shown to the user. If the numbers differ, A's value is used and the disagreement recorded. The harness can compare A alone, B alone, and the union; only A has been run.

### 3.4 Case builder (`core/case.py`)
Validates facts, sets missing fields to `unknown` (never a default), and computes derived fields (trimester from weeks) with a record of how each value was derived.

### 3.5 Rule engine (`rules/`)
- Loads versioned YAML files, validates them against a schema, and evaluates them against a `Case`.
- No dynamic code execution: conditions are a small declarative language (`all` / `any` / `not`, comparisons on known fields, symptom state checks).
- Each rule carries id, severity, condition, source (document, version, page), and Hindi and English rationale text.
- Conditions use three-valued logic: true, false, or cannot tell. An unknown value never counts as normal (D-002).
- Returns every fired rule, plus `missing_critical_fields` for rules that could not be evaluated. Missing fields are
  reported even when a rule fires (D-003).
- Aggregation: highest severity wins; if no rule fires but critical fields are missing, the result is `INSUFFICIENT_INFO`;
  otherwise `MONITOR`.
- "Missing" is taken from a rule's `requires` list, so the loader rejects a rule that does not list every name its
  condition uses.
- Entry points: `loader.py` (load and validate), `conditions.py` (the language), `evaluator.py` (the decision),
  `testing.py` and `check.py` (embedded rule tests).

### 3.6 Summary renderer (`render/`)
- Fixed Hindi and English templates filled from the assessment; **no free-form model-generated medical text**.
- Includes: decision, reasons with citations, what was heard (transcript), what was understood (extracted facts), what is missing, and the disclaimer.

### 3.7 API (`api/`, FastAPI)

| Endpoint | Purpose |
|---|---|
| `POST /transcribe` | audio → transcript, quality and segments |
| `POST /extract` | text → `CaseFacts`; `extractor: "a"` uses A only; `"b"` and `"auto"` both use the union if an LLM is configured (there is no B-only mode) |
| `POST /assess` | `CaseFacts` or text → assessment; `extractor: "a"` skips the LLM |
| `POST /assess-audio` | audio → full pipeline result |
| `GET /rules/version` | rule set version and source list |
| `GET /health` | liveness |

Errors: `400` empty or unreadable audio, `413` file too large or audio too long, `422` no text or facts, `429` rate limit, `503` speech
extra not installed. The POST endpoints are rate limited per IP.

**Gap:** the audio endpoints transcribe inside an `async` handler, so one transcription blocks every other request to that
process, including `/health`. Acceptable for a local demo; move it to a worker thread before deploying.

### 3.8 UI (`ui/`, Streamlit)
One page in Hindi or English, in three steps:
1. **Describe:** record, upload or type. Audio is transcribed at once, but only into an editable text box.
2. **Result:** the decision, the rules that fired with their sources, and what is still to ask.
3. **Confirm each sign:** Yes / No / Don't know, filled in from what was heard. Each change re-runs the rule engine (D-018).

It also offers a summary download, invented examples, and a notice when a blood pressure was heard, since no rule uses it.
The LLM extractor is off until switched on, with a notice that the text leaves the computer. Theme and limits are in
`.streamlit/config.toml`. `start.bat` makes the app reachable only from the same computer.

The UI calls `Pipeline` directly rather than the API (D-013), so the API's rate limit does not apply to it.

### 3.9 Evaluation harness (`eval/`)
`run_eval.py` runs the text pipeline over the scripted cases and writes decision accuracy, a confusion matrix, per-sign recall
with confidence intervals, false alarms, extraction F1 and an error table to `docs/evaluation.md`. `--audio` adds WER, CER
and transcription latency; it does not score decisions made from audio yet. `make_cases.py` generates the case file and
overwrites it each time. **Planned:** a results table in the README.

## 4. Data contracts

Defined in `core/schemas.py`. The examples use the input "चौंतीस हफ्ते, खून आ रहा है, बुखार नहीं है" and are shortened
where marked with `…`.

**`CaseFacts` (extractor output)**
```json
{
  "gestational_weeks": {"value": 34, "state": "present", "evidence": "34 हफ्ते", "source": "extractor_a"},
  "vitals": {},
  "symptoms": [
    {"name": "vaginal_bleeding", "state": "present", "evidence": "खून आ रहा है", "source": "extractor_a"},
    {"name": "fever", "state": "absent", "evidence": "बुखार नहीं है", "source": "extractor_a"}
  ],
  "uncertainty": []
}
```
- `state` is always one of `present | absent | unknown`. A symptom that is not listed is `unknown`.
- `vitals` may hold `bp_systolic` and `bp_diastolic`. For numeric fields `state` follows `value` and cannot be set separately.
- `source` is `extractor_a`, `extractor_b`, `both`, or `worker` for a checklist answer. Extractor A's `evidence` quotes the **normalised** text.

**`Assessment` (engine output)**
```json
{
  "decision": "REFER_NOW",
  "fired_rules": [
    {
      "id": "DS-001",
      "name": "vaginal_bleeding",
      "severity": "REFER_NOW",
      "evidence": ["vaginal_bleeding: present"],
      "source": {"doc": "My Safe Motherhood: Booklet for Expecting Mothers", "page": "14-15"},
      "rationale": {"hi": "…", "en": "…"}
    }
  ],
  "missing_critical_fields": ["convulsions", "severe_abdominal_pain", "…"],
  "follow_up_questions": [{"hi": "क्या दौरे या झटके पड़े हैं?", "en": "Has there been any convulsion or fit?"}, "…"],
  "uncertainty": [],
  "rules_version": "0.1.0",
  "disclaimer": "decision_support_not_diagnosis"
}
```

**`PipelineResult` (what the API returns)** wraps both, with `transcript`, `normalised`, `summary` (hi/en), `message`,
`extractors_used`, `asr_segments`, `bp_not_assessed` and a `status`:

| `status` | Meaning | `assessment` |
|---|---|---|
| `ok` | Assessed | set |
| `out_of_scope_notice` | Medicine or dose mentioned; assessed anyway, with a notice added | set |
| `needs_confirmation` | Audio unclear | `null` |
| `no_speech` | Empty text or silence | `null` |

Clients must check for a null `assessment` and never show it as "no danger".

## 5. Rule file design

Rules are data, not code. `danger_signs.yaml` holds six symptom rules, DS-001 to DS-006, from SRC3. Every value below marked
`<<…>>` is a placeholder: **copy it from the cited guideline and cite the page; do not invent thresholds.** The candidate
symptom list also comes from the guideline, not from memory. The loader refuses any file that still contains `<<`.

```yaml
# rules/danger_signs.yaml
rules_version: 0.1.0
sources:
  - id: SRC3
    title: "My Safe Motherhood: Booklet for Expecting Mothers"
    url: "https://nhm.gov.in/…/my_safe_motherhood_booklet_english.pdf"
rules:
  - id: DS-001
    name: vaginal_bleeding
    severity: REFER_NOW
    when:
      symptom: {name: vaginal_bleeding, state: present}
    requires: [vaginal_bleeding]          # unknown => ask, never assume absent
    follow_up: {hi: "क्या योनि से खून आ रहा है?", en: "Is there bleeding from the vagina?"}
    source: {ref: SRC3, page: "14-15"}    # page still to be verified
    rationale: {hi: "…", en: "…"}
    tests:
      positive: ["vaginal_bleeding=present"]
      negative: ["vaginal_bleeding=absent", "vaginal_bleeding=unknown"]

# rules/vitals.yaml.example: a template, NOT loaded
  - id: VT-001
    name: high_blood_pressure
    severity: REFER_NOW
    when:
      any:
        - {field: bp_systolic, op: ">=", value: "<<from guideline>>"}
        - {field: bp_diastolic, op: ">=", value: "<<from guideline>>"}
    requires: [bp_systolic, bp_diastolic]
    source: {ref: SRC1, page: "<<n>>"}
    rationale: {hi: "<<…>>", en: "<<…>>"}
    tests: {positive: ["<<…>>"], negative: ["<<…>>"]}
```
The loader rejects a rule without a source and page, a rationale in both languages, or both positive and negative tests, so
such a rule fails CI and stops the app from starting. It also rejects duplicate ids, unknown source references, and files
with different `rules_version` values.

**Adding a danger sign** touches five places:
1. A rule in `rules/*.yaml`, including `requires`, `follow_up` and `tests`; bump `rules_version` in every rule file.
2. Patterns in `nlp/lexicon.py` under exactly the same symptom name. Without them Extractor A can never hear the sign, and
   every assessment stays at `INSUFFICIENT_INFO` or higher.
3. A label in `render/templates.py` (`SYMPTOM_LABEL`), or the summary shows the raw name.
4. Evaluation cases, positive and negated. `eval/make_cases.py` has its own list of signs.
5. Source pages and coverage status in `SOURCES.md`.

## 6. Request flow

Audio through the API:

```mermaid
sequenceDiagram
    participant C as API client
    participant API as API
    participant P as Pipeline
    participant ASR as ASR
    participant EX as Extractors
    participant RE as Rule engine

    C->>API: POST /assess-audio
    API->>API: rate limit, size check
    API->>P: assess_audio(bytes)
    P->>ASR: transcribe(audio)
    ASR-->>P: segments + confidence
    alt silence
        P-->>C: no_speech, ask to record again
    else low confidence
        P-->>C: needs_confirmation + transcript
        C->>API: POST /assess with the corrected text
    else ok
        P->>EX: extract(text), normalised inside
        EX-->>P: CaseFacts (+ uncertainty)
        P->>RE: evaluate(Case)
        RE-->>P: Assessment (fired rules, missing fields)
        P-->>C: decision + evidence + follow-ups + summary
    end
```

In the UI the worker records, checks or edits the text, presses **Check**, then confirms each sign. The UI makes the same
`Pipeline` calls in its own process.

## 7. Failure modes and fallback behaviour

| Failure | Detection | Behaviour |
|---|---|---|
| Silence or noise | `no_speech_prob`, empty transcript | Ask to record again. |
| Low ASR confidence | `avg_logprob` below threshold | API: return the transcript without an assessment. UI: warn and show it for editing. |
| Extractors disagree | Merger | Take the union for danger signs; show the disagreement. |
| LLM invalid JSON | pydantic validation | Retry once, then fall back to Extractor A only; mark `extractor_b_unavailable`. |
| LLM timeout or network error | 20 s timeout, exception | Fall back to Extractor A at once, without a retry; same mark. |
| Critical field missing | Rule `requires` | `INSUFFICIENT_INFO` plus follow-up question. |
| Out-of-scope content (for example a drug question) | Keyword check | Decline that part and recommend asking a doctor; danger signs in the same text are still assessed. |
| Rule file invalid | Startup validation | Refuse to start; never run with a partial rule set. |
| Whisper not installed | Import error | API returns `503`; text input keeps working. |
| Audio file unreadable | Decoder error | API returns `400`; the UI asks to record again or type. |
| Negation misread | Not detected automatically | Unclear wording stays `present`; the worker sees every sign and can correct it. |

## 8. Privacy and security

- No names, phone numbers or ID numbers are requested; the UI says not to speak them.
- Audio is held in memory and dropped after the request. Logs hold decisions and rule ids, not transcripts.
- **With Extractor B enabled, the text is sent to the configured LLM provider.** It is off by default, and the UI says so beside the switch.
- API: rate limiting per IP (30 requests a minute, in memory) and an upload cap. **Gap:** the UI has an upload cap but no rate limit (D-013).
- No persistence. The LLM key comes only from the environment; `.env` is git-ignored.
- **Planned:** pin dependencies (they are minimum versions today) and enable Dependabot.

## 9. Deployment

- **Now:** one Docker image. `docker-compose.yml` runs it twice, as the API (port 8000) and the UI (port 8501), sharing a
  volume for the Whisper model. The build has not been verified.
- **Planned demo:** a free or cheap host. Use a smaller Whisper model if CPU latency is too high; record the choice in
  `DECISIONS.md` (O-6).
- **Offline mode (stretch):** a smaller ASR model plus Extractor A only, no network calls. The evaluation reports the accuracy cost of going offline.
- **LLM gateway integration (stretch):** point `SANRAKSHA_LLM_BASE_URL` at my gateway's OpenAI-compatible endpoint; no code changes.

| Variable | Default | Used by |
|---|---|---|
| `SANRAKSHA_WHISPER_MODEL` | `small` | API, UI |
| `SANRAKSHA_LLM_BASE_URL`, `SANRAKSHA_LLM_MODEL` | unset (LLM off) | API, UI, evaluation |
| `SANRAKSHA_LLM_API_KEY` | empty | API, UI, evaluation |
| `SANRAKSHA_RATE_LIMIT_PER_MIN` | `30` | API only |
| `SANRAKSHA_MAX_UPLOAD_BYTES` | `5000000` | API only |

## 10. Repository layout

```
sanraksha-v2/
├── README.md · plan.md · architecture.md · DECISIONS.md · SOURCES.md · CLAUDE.md
├── pyproject.toml           # extras: api, ui, asr, dev, all
├── Dockerfile · docker-compose.yml · Makefile
├── src/sanraksha/
│   ├── pipeline.py          # wires everything together
│   ├── asr/engine.py        # engine interface, faster-whisper wrapper, quality gate
│   ├── nlp/                 # normalize.py, lexicon.py (synonyms, clauses), negation.py
│   ├── extract/             # extractor_a.py, extractor_b.py, merger.py
│   ├── core/                # schemas.py, case.py
│   ├── rules/               # loader, conditions, evaluator, testing, check, *.yaml
│   ├── render/              # templates.py (fixed hi/en text), summary.py
│   └── api/app.py           # FastAPI app
├── ui/app.py                # Streamlit app
├── .streamlit/config.toml   # theme, upload cap
├── requirements.txt         # used by Streamlit Community Cloud
├── start.bat                # double-click launcher for Windows
├── eval/
│   ├── make_cases.py        # generates cases/cases.jsonl
│   ├── run_eval.py          # writes docs/evaluation.md
│   └── audio/               # planned: NAME.wav + NAME.txt, consented recordings
├── tests/                   # fixtures/rules_test.yaml has deliberately fake thresholds
├── docs/evaluation.md       # generated, do not edit by hand
└── .github/workflows/ci.yml
```

## 11. Testing strategy

- **Unit:** normaliser, negation logic, merger, rule evaluator, rule-file validation.
- **Rule tests:** every rule has positive and negative cases, enforced by the loader and CI.
- **Property test:** adding an unrelated symptom to random facts never lowers a referral. **Planned:** the stronger version, that
  no combination of facts gives a lower severity than any single fired rule.
- **Pipeline and API:** fake ASR engine and fake LLM transport, so no model download or network is needed.
- **UI and evaluation:** Streamlit tests of the whole flow, and a full text evaluation run that fails on any silent miss.
- **Regression:** every missed case from evaluation becomes a permanent test.
- **Not tested automatically:** real Whisper (only its audio decoder), a real LLM, the Docker build, audio evaluation.

## 12. Open questions

Tracked in one place: the "Open decisions" table at the end of [`DECISIONS.md`](./DECISIONS.md).
