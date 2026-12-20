# SanRaksha 2.0

Hindi voice decision support for ASHA workers: speech → transcript → structured facts →
cited rule engine → Hindi/English summary.

> **Decision support only. Not a diagnosis.** Follow local protocol and contact a doctor.
> Prototype: rules are not yet reviewed by a clinician (see *Known limitations*).

Docs: [`plan.md`](plan.md) · [`architecture.md`](architecture.md) · [`DECISIONS.md`](DECISIONS.md) ·
[`SOURCES.md`](SOURCES.md) · [`docs/evaluation.md`](docs/evaluation.md)

## How it decides
1. **ASR** (faster-whisper) → transcript, with confidence checks (silence / unclear audio is never assessed).
2. **Normaliser** → Devanagari digits, Hindi number words ("एक सौ चालीस बटा नब्बे" → `140/90`), Hinglish spellings.
3. **Extractor A** (lexicon + negation) and optional **Extractor B** (LLM, schema-validated), merged recall-first.
4. **Rule engine** (YAML, cited, three-valued logic): the *only* thing that decides.
   `REFER_NOW / REFER_SOON / MONITOR / INSUFFICIENT_INFO`. A danger sign always wins; anything not mentioned is
   *unknown*, never "absent", so `MONITOR` requires every sign to be explicitly ruled out.
5. **Fixed templates** → Hindi/English summary with rule ids, source document and page. No model-written medical text.

## Run it locally

**On Windows, double-click `start.bat`.** The first run installs what it needs, and the first recording downloads the speech
model (about 500 MB). After that it works offline. For everything else:

Needs Python 3.10+ (3.12 recommended). Commands are for macOS/Linux; on Windows use `py -m venv .venv` and
`.venv\Scripts\activate`.

```bash
cd sanraksha-v2
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,api,ui]"        # core + API + UI + tests (no speech model yet)
make test                              # all tests should pass
make check-rules                       # validates rules and their embedded tests
```

**Web UI (speak, upload, type, or try an example; then confirm each sign):**
```bash
streamlit run ui/app.py                # opens http://localhost:8501
```

**API:**
```bash
uvicorn sanraksha.api.app:app --reload --port 8000     # docs at http://localhost:8000/docs
curl -s -X POST localhost:8000/assess -H 'content-type: application/json' \
  -d '{"text":"खून आ रहा है, बुखार नहीं है"}'
```

**Voice input (Whisper).** Install the speech extra; the model downloads on first use (internet needed once,
`small` is ~500 MB):
```bash
pip install -e ".[asr]"
export SANRAKSHA_WHISPER_MODEL=small     # tiny | base | small | medium: pick by accuracy vs CPU speed
streamlit run ui/app.py                  # recordings are now written into the text box
```
Without the extra, audio endpoints return `503` with a clear message and text input keeps working.

**Optional LLM extractor** (any OpenAI-compatible endpoint, later your own gateway):
```bash
export SANRAKSHA_LLM_BASE_URL=https://api.openai.com/v1
export SANRAKSHA_LLM_MODEL=<model-name>
export SANRAKSHA_LLM_API_KEY=<key>        # never commit this
```
In the web UI, also switch on "Also use an AI model" in the sidebar; the text is then sent to that service.
If it is unset or fails, the system falls back to Extractor A and records `extractor_b_unavailable`.

**Evaluation (reproduces `docs/evaluation.md`):**
```bash
make eval                                      # text pipeline, Extractor A, no network
python eval/run_eval.py --extractor union      # compare with LLM (needs LLM env vars)
python eval/run_eval.py --audio --whisper-model base   # WER/CER: put NAME.wav + NAME.txt in eval/audio/
```

**Docker:** `docker compose up --build` → API on :8000, UI on :8501.

### Other settings
| Variable | Default | Meaning |
|---|---|---|
| `SANRAKSHA_WHISPER_MODEL` | `small` | Whisper size |
| `SANRAKSHA_RATE_LIMIT_PER_MIN` | `30` | per-IP requests/min (in-memory) |
| `SANRAKSHA_MAX_UPLOAD_BYTES` | `5000000` | upload cap |

## Rules and sources
`src/sanraksha/rules/danger_signs.yaml` holds six danger signs transcribed from SRC3 *My Safe Motherhood* (see
`SOURCES.md`). To extend: copy value + page from the guideline into a new rule (source, Hindi + English
rationale, positive and negative tests are mandatory), run `make check-rules` and `make test`.
Blood-pressure and other thresholds are intentionally **not** included yet: see `rules/vitals.yaml.example`.

## Known limitations
- **Rules are unreviewed.** Page numbers (`14-15`) and wording must be verified against the PDF and a clinician
  (ANM/nurse/medical student) must review `danger_signs.yaml` before any public claim.
- Only the six SRC3 danger signs exist. BP thresholds, headache/blurred vision, reduced fetal movement etc. are TODO from SRC1/SRC2/SRC4.
- Tested with a synthetic voice only. Whisper can mishear a sign, so always read the text and confirm each sign.
- Denials in unusual wording may stay "present" (a false alarm by design, D-017); correct them in the checklist.
- The lexicon matches "खून" etc. broadly (recall-first), so phrases like "खून की कमी" will cause false alarms by design.
- `docs/evaluation.md` uses **templated scripted cases written by the same author as the lexicon**. Near-perfect
  scores are an optimistic self-test, not evidence of real-world accuracy. Add hand-written and volunteer-spoken
  cases (and a fresh held-out set) before quoting any number. See D-007.
- Standard Hindi/Hinglish only. In-memory rate limiting. Not a medical device.

## Layout
```
src/sanraksha/  core (schemas, case) · rules (loader, evaluator, YAML) · nlp · extract · asr · render · api · pipeline.py
ui/app.py       Streamlit app            eval/   cases + harness            tests/   unit, property, API, UI smoke
```
