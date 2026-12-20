# CLAUDE.md

SanRaksha 2.0: Hindi/Hinglish voice decision support for ASHA workers. Speech → transcript → structured facts → cited YAML
rules → templated Hindi/English summary. It supports referral decisions and never diagnoses. Prototype, invented cases only.

Read before changing behaviour: `plan.md` (status in section 0, next tasks in 9.2), `architecture.md` (how it works),
`DECISIONS.md` (why), `SOURCES.md` (clinical sources).

## Commands

The owner works on Windows, where `make` is not on PATH. Run these from this folder with the venv's Python:

```powershell
.venv\Scripts\python.exe -m pytest -q                         # all tests; no network or models needed
.venv\Scripts\python.exe -m pytest -q tests/test_rules.py     # one file; add -k NAME for one test
.venv\Scripts\python.exe -m ruff check src tests eval ui
.venv\Scripts\python.exe -m sanraksha.rules.check             # validate rules and their embedded tests
.venv\Scripts\python.exe eval/run_eval.py                     # overwrites docs/evaluation.md; --out PATH to avoid that
.venv\Scripts\python.exe -m streamlit run ui/app.py --server.address=localhost
.venv\Scripts\python.exe -m uvicorn sanraksha.api.app:app --reload --port 8000
```

`start.bat` is the double-click launcher for non-developers.

Set `PYTHONUTF8=1` for scripts that print Hindi. CI runs lint, tests and the rule check. Fresh install:
`pip install -e ".[dev]"`, plus `.[asr]` for speech.

## Safety rules (do not break these)

1. Only `rules/evaluator.py` decides risk. Never let an LLM, the UI or the API set or change a decision.
2. Unknown is never absent. Do not default a missing value; `MONITOR` requires every sign to be explicitly denied.
3. Fail toward referral: present beats absent beats unknown. A false alarm is better than a miss.
4. Never write a clinical threshold, danger sign, page number or citation from memory. It must come from a document in
   `SOURCES.md`. If you cannot verify it, leave a `<<placeholder>>` in a `.yaml.example` file and say so.
5. User-facing medical text comes only from the rule files and `render/templates.py`, in both Hindi and English.
6. Never log or store transcripts or audio, and never add real patient data. Keep the disclaimers visible.

## Known limits: check before trusting a result

- `docs/evaluation.md` scores come from templated cases by the lexicon's author. Do not quote them as accuracy.
- Only six signs are checked. BP is extracted but no rule uses it; the app must keep saying so until `vitals.yaml` exists.
- Negation (`nlp/negation.py`, D-017) errs toward `present`. Never add a filler word without a test that it cannot hide a symptom.
- `av` must stay below 17 until faster-whisper supports newer versions (D-019). The fake ASR engine will not reveal a break.

## Working in this code

- `Pipeline` in `pipeline.py` is the single path; the API, UI and evaluation all call it. The UI does not use the API,
  and its checklist answers go back through `assess_facts`; never compute a decision in the UI (D-018).
- Adding a danger sign touches five places: see the checklist in architecture.md section 5. Symptom names must match exactly
  between the rule, `nlp/lexicon.py` and `SYMPTOM_LABEL`.
- `rules/*.yaml` files are all loaded at startup and must share one `rules_version`; `.yaml.example` files are ignored.
- `tests/fixtures/rules_test.yaml` has deliberately fake thresholds. Never copy them into real rules.
- Lexicon changes: write the failing Hindi test first, and cover the present, negated, unpunctuated and Hinglish forms.
  Tune on the `dev` split only, never on `held_out`.
- `normalize()` must stay idempotent. Its output, not the raw text, is what Extractor A's patterns match and its evidence quotes.
- `eval/cases/cases.jsonl` and `docs/evaluation.md` are generated. Change `eval/make_cases.py` or `eval/run_eval.py` instead.
- Tests use a fake ASR engine and a fake LLM transport. Keep them offline.

## Process

- A rule change needs its source page and tests in the same commit. A missed danger sign becomes a permanent regression test.
- Record a design choice as a new `D-0xx` entry in `DECISIONS.md`, and tick plan.md items only once verified.
- **Git:** check `git rev-parse --show-toplevel` before any git command that writes. If it prints the home directory, this project has
  no repo of its own yet (plan.md Phase A), and `git add -A` would stage personal files. Do not commit until that is fixed.
