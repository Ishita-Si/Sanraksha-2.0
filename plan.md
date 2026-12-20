# SanRaksha 2.0: Project Plan

> **Status:** v0.2, updated 2026-12-21 · **Owner:** Ishita Singh · **Repo:** new repo `sanraksha-v2` (not a fork)
> Companion docs: [`architecture.md`](./architecture.md) (how it works) · [`DECISIONS.md`](./DECISIONS.md) (why) · [`SOURCES.md`](./SOURCES.md) (clinical sources)

## 0. Where the project stands

The app works end to end on a local computer: speech or text → facts → rule engine → Hindi/English summary, with a checklist
the worker confirms. Start it with `start.bat` on Windows.

Checked on 2026-12-21: all tests and lint pass, the evaluation shows no silent miss on 124 text cases, and six clips from a
synthetic Hindi voice went through real Whisper (`small`, about 7–17 s each on this CPU). One clip was misheard ("खून" as
"कुन"); the sign stayed *unknown* and the app asked about it. That is a smoke test, not a WER measurement.

**Ready for local use with invented cases. Not ready for real patients or a public demo.** What blocks that:

1. **Rules are unreviewed.** Page numbers and wording still need checking against the PDF, then by a domain reviewer.
2. **Only six signs are checked.** Blood pressure is noted but not assessed, and the app says so.
3. **No accuracy evidence from real speakers.** All cases are scripted by the same author as the lexicon.
4. **The UI has no rate limit** (D-013), and the Docker build is unverified.

## 1. One-line pitch

A Hindi voice assistant that helps an ASHA worker spot pregnancy danger signs and decide on referral: she speaks, it transcribes, extracts structured facts, checks them against official guideline rules, and returns a cited, explainable recommendation. **It supports decisions; it never diagnoses.**

## 2. Problem and users

- **Primary user:** an ASHA worker doing a home visit, often with low connectivity and a hurry.
- **Problem:** recognising danger signs and referring on time depends on memory and paperwork. Existing tools are mostly English, form-based and online.
- **Why this project:** it extends my earlier SanRaksha work (offline maternal-health NLP, bilingual speech) into a stricter, measurable, explainable system.
- **Attribution:** the original SanRaksha was a team project. Before using the name, confirm with the teammates, credit them in the README, and write all code fresh (no copying from the old repo).

## 3. Goals and non-goals

**Goals**
1. End-to-end flow: Hindi speech → transcript → structured case → rule-based assessment → Hindi/English summary with citations.
2. Every recommendation traces to a named rule and a named source document.
3. Honest measurement: ASR error, extraction accuracy, danger-sign recall, false-alarm rate, latency.
4. A public live demo that uses **invented cases only**.

**Non-goals (v1)**
- Diagnosis, treatment advice, drug or dosage suggestions.
- Storing or processing real patient data.
- Dialects beyond standard Hindi and Hinglish.
- User accounts, dashboards, or district analytics (these were in the old project; not needed to prove the idea).

## 4. Success criteria (hypotheses to test, not promises)

| Metric | Target | Notes |
|---|---|---|
| Danger-sign recall (end to end, scripted cases) | ≥ 95%, report per sign with confidence intervals | Small n, so say so plainly. |
| Silent misses on injected danger cases | 0 | Any miss becomes a regression test. |
| Field extraction F1 (weeks, BP, symptoms) | report, no fixed target | Compare rule-based vs LLM vs union. |
| Hindi ASR word error rate | report per model size | Choose size by accuracy vs CPU latency. |
| End-to-end latency on CPU | report p50 / p95 | Demo should stay usable. |
| Rule coverage | 100% of rules have a positive and a negative test | Enforced in CI. |

**Measured so far** (Extractor A, 124 templated text cases, rules 0.1.0):

| Metric | Result | What it is worth |
|---|---|---|
| Danger-sign recall | 49/49 (95% CI 92.7–100%) | Optimistic: cases and lexicon share an author. |
| Silent misses | 0 | Met on this set. B1–B3 were found outside the earlier set, so others may exist. |
| False-alarm rate | 0/36 (95% CI 0–9.6%) | Broad matches such as "खून की कमी" (anaemia) do false-alarm. |
| Field extraction F1 | 100% (Extractor A only) | Extractor B and the union have not been run. |
| WER / CER | not measured | Needs recordings. |
| End-to-end latency with audio | not measured properly | About 7–17 s for six short clips, `small` model. |
| Rule coverage | 6/6 | Met. |

## 5. Scope

**MVP (must ship)**
- Browser mic or file upload → transcript (faster-whisper).
- Extraction to a fixed schema with present / absent / unknown per symptom, including Hindi negation.
- YAML rule engine with citations; outputs `REFER_NOW`, `REFER_SOON`, `MONITOR`, or `INSUFFICIENT_INFO`.
- Templated Hindi/English ASHA summary (no free-form generation of medical text).
- Evaluation harness plus a results table in the README.
- Docker, CI, live demo.

`REFER_SOON` is supported by the engine, but no current rule uses it: all six rules are `REFER_NOW`.

**Stretch**
- Offline mode with a smaller model and rule-only extraction.
- Route LLM calls through my own LLM gateway project.
- Follow-up question prompts when critical fields are missing.

## 6. Safety rules (hard constraints)

1. The risk decision comes only from the deterministic rule engine, never from an LLM.
2. Missing or low-confidence critical information leads to `INSUFFICIENT_INFO` with a follow-up question, never a guess.
3. Any danger-sign rule firing wins over everything else (fail toward referral).
4. Rules are transcribed from cited guideline documents with page references. A person with relevant domain knowledge (ANM, nurse, or medical student) reviews the rule file before any public claim.
5. The UI and README state: decision support, not a diagnosis; follow local protocol and call a doctor.
6. No names, phone numbers, or ID numbers are collected, and audio is processed in memory and not stored by default.

## 7. Data plan

- **No real patient data.** All cases are scripted by me from guideline content.
- **Case set:** 60–100 scripted Hindi/Hinglish cases covering each danger sign (positive), the same sign negated (negative), mixed cases, missing information, and noisy phrasing.
- **Recordings:** 40+ cases read aloud by volunteers who consent to the recordings being used for evaluation. Store only if consented; keep the repo audio-free if consent doesn't cover publishing.
- **Ground truth:** for each case, expected structured fields and expected decision, written from the guideline before running any model, and spot-checked by a second person.
- **Split:** keep a held-out test set untouched until final evaluation.

**Current state:** 124 cases, all generated by `eval/make_cases.py` (104 dev, 20 held-out). There are no recordings, no
volunteer phrasing and no second-person check. One held-out case has already been used for a fix (D-007), so the final
numbers need a **fresh** held-out set.

- Put hand-written cases in their own file. `make cases` overwrites `eval/cases/cases.jsonl`, and the evaluation
  currently reads only that file, so the runner must be extended to load both.
- Include unpunctuated and "not stopping" phrasings, as the 43 cases added for B5 do.

## 8. Evaluation plan

1. **ASR:** WER and CER per Whisper size (tiny, base, small, plus one larger for reference) on recorded cases.
2. **Extraction:** field-level precision, recall and F1 for (a) lexicon + negation rules, (b) LLM with schema validation, (c) union of both.
3. **Safety:** per-sign recall, false-alarm rate, and a "negation torture set" (e.g. "bleeding nahi hai" must not fire).
4. **End to end:** decision accuracy vs ground truth, with a confusion matrix.
5. **Performance:** latency p50 / p95 on CPU.
6. **Robustness:** noisy audio (add background noise), speaker variation, number words ("एक सौ चालीस" for 140).

## 9. Milestones

The original five-week breakdown is kept as a record in 9.1. The remaining work is in 9.2, ordered by priority and
without dates, since it has to fit around exams.

### 9.1 Original plan: status

Ticked means the code exists and is covered by a test or was run on 2026-12-21. *Partial* items stay unticked.

**Week 1: foundations and the rule engine**
- [ ] Create the repo, license, CI skeleton, `DECISIONS.md`. *Partial: no LICENSE, no commits, and no repo of its own yet.*
- [ ] Pin source documents in `SOURCES.md` (exact title, version, URL). *Partial: SRC1 links to a homepage, not the document; SRC1 and SRC3 have no year.*
- [x] Define pydantic schemas (case, symptom state, assessment).
- [x] **Hand-code:** the YAML rule loader and evaluator, with unit tests for every rule.
- [ ] Draft the first 10 rules from sources with page numbers. *Partial: 6 rules, pages unverified.*

**Week 2: speech and extraction**
- [x] faster-whisper wrapper returning segments plus confidence signals. *Run on six synthetic clips; unit tests use a fake engine.*
- [x] Hindi normaliser (number words, Devanagari digits, Hinglish spellings).
- [x] **Hand-code:** lexicon and negation extractor. *Reworked for B1–B3 (D-017).*
- [x] LLM structured extractor behind a provider-agnostic adapter, with schema validation and retries. *Tested with a fake transport only.*
- [x] Build the first 30 scripted cases and the evaluation runner.

**Week 3: assessment, summaries, API**
- [x] Wire extraction → rules → assessment with a full audit trail.
- [x] Templated Hindi/English summaries.
- [x] FastAPI endpoints (`/transcribe`, `/extract`, `/assess`, `/assess-audio`).
- [x] Follow-up question logic for `INSUFFICIENT_INFO`.
- [ ] Reach 60+ cases; record volunteers. *Partial: 81 cases, no recordings.*

**Week 4: evaluation and hardening**
- [ ] Run all evaluations; fill the results table honestly (including failures). *Partial: Extractor A on text only.*
- [ ] Negation torture set, noise tests, and regression tests for every miss. *Partial: 18 single-sign negations; no noise tests.*
- [ ] Domain-knowledge review of the rule file; fix issues.
- [ ] Error analysis write-up: where and why it fails.

**Week 5: demo, docs, launch**
- [x] Streamlit UI with mic input, evidence view, and disclaimers.
- [ ] Docker image and deployment; daily-limit protections on the demo. *Partial: Docker files written, build not verified; not deployed.*
- [ ] README: problem, architecture diagram, results table, limitations, how to run. *Partial: no diagram or results table.*
- [ ] Short write-up or blog post of the evaluation.
- [ ] Update resume and pin the repo.

### 9.2 Remaining work

**Phase A: make it a real repo**
- [ ] Run `git init` in this folder, so the project stops being untracked content of the home-directory repo; first commit.
- [ ] Add a LICENSE; confirm the name and credits with the original teammates (section 2).
- [ ] Push to GitHub and confirm CI is green there.

**Phase B: close the safety gaps (before any new feature)**

**Done 2026-12-21.** Descriptions below are of the original problem. See D-017 for the fix and its limits.
- [x] **B1. Negation scope.** Must hold with no punctuation, in both orders:
  - "बुखार नहीं है खून आ रहा है" and "खून आ रहा है बुखार नहीं है" → bleeding present, `REFER_NOW`
  - the same with all other signs denied → `REFER_NOW`, never `MONITOR`
  - "बुखार या दौरा नहीं है" → both still absent
- [x] **B2. Negated verbs that mean the symptom continues.** "खून बंद नहीं हो रहा", "खून रुक नहीं रहा", "बुखार उतर नहीं रहा" and
  "दर्द सहन नहीं हो रहा" are all read as *absent* today; each must be *present*.
- [x] **B3. "पर" meaning "on".** It is treated as "but", so "पेट पर दर्द है" is split and the pain is lost.
- [x] **B4. Rules without `requires`.** The loader accepts them, and such a rule can let an unknown sign end as `MONITOR`,
  which breaks D-008. Reject any rule whose `when` uses a name missing from `requires`, and update the test fixture.
- [x] **B5.** Add B1–B3 phrasings to the evaluation cases and re-run. Done: 43 new dev cases, and CI now fails on any silent miss.

**Phase C: clinical content**
- [ ] Check DS-001..006 wording and pages against the SRC3 PDF. `SOURCES.md` says pages 14–16 and the rule file says 14-15; make them agree.
- [ ] Complete the SRC1 and SRC3 entries in `SOURCES.md` (direct URL, year or version).
- [ ] Write `vitals.yaml` from SRC2/SRC4. Until then a spoken BP is extracted and displayed, but never affects the decision.
- [ ] Add other signs (headache, blurred vision, reduced fetal movement, leaking fluid) only where a source lists them.
  Each needs a rule, lexicon patterns, a `SYMPTOM_LABEL` entry and evaluation cases.
- [ ] Domain reviewer signs off; record name, role and date in `SOURCES.md`.

**Phase D: evidence**
- [ ] Hand-written cases and a fresh held-out set, spot-checked by a second person.
- [ ] 40+ consented recordings; WER/CER and latency for tiny, base and small.
- [ ] Extend `--audio` to score decisions, not only transcripts. Today it reports WER, CER and transcription latency.
- [ ] Compare Extractor A, B and the union. Tune the ASR confidence thresholds.
- [ ] Noise tests and the error-analysis write-up. Resolve the open decisions in `DECISIONS.md`.

**Phase E: launch**
- [ ] Rate and upload limits that cover the UI (D-013), and a spend cap if an LLM is used.
- [x] Tell users in the UI when the LLM extractor is on, because the text then leaves the machine. *Also off until switched on.*
- [ ] Verify the Docker build; deploy with invented cases only.
- [ ] README diagram and results table; write-up; resume.

## 10. Process

- **Commits:** small and frequent; one concern per commit.
- **Branching:** `main` stays green; features on branches with PRs, even solo.
- **CI:** lint, unit tests, rule-coverage check, and a text-only smoke evaluation (run inside the test suite). It fails
  on any silent miss. *To add:* type-check.
- **DECISIONS.md:** one short entry per decision ("chose X over Y because Z"). Expected entries: ASR model choice, negation approach, union vs single extractor, why rules are YAML, demo hosting.
- **Rule changes** require a test and a source reference in the same PR.

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Whisper Hindi accuracy is weak on medical phrasing | Compare model sizes; add a domain vocabulary list; report WER honestly; fall back to text input. |
| A danger sign is silently recorded as absent | Filler-word negation (D-017); worker confirms each sign; regression test per miss; CI fails on any silent miss. |
| Clinical content is wrong | Cite sources per rule; domain-knowledge review; conservative wording; no dosage or diagnosis. |
| Over-claiming from a small scripted set | State n, show confidence intervals, call it a prototype evaluation, not clinical validation. |
| Name and credit issues with the original team | Ask teammates, credit them, use new code. |
| Text sent to a third-party LLM | Off by default; invented cases only; disclose it in the UI. |
| Demo abuse or cost | Rate limits, no stored audio, small models, spend cap if any API is used. |
| Scope creep | Anything not in section 5 MVP waits until MVP ships. |

## 12. Definition of done

- [ ] All MVP items in section 5 shipped and deployed.
- [x] Phase B closed, with no known silent miss.
- [ ] Results table in the README matches the evaluation scripts (`make eval` reproduces it).
- [ ] CI green; every rule has positive and negative tests.
- [x] Disclaimers visible in the UI and README.
- [x] Known limitations section written.
- [ ] Rule file reviewed by someone with domain knowledge.

## 13. Deliverables

- Public repo with README, `plan.md`, `architecture.md`, `DECISIONS.md`, `SOURCES.md`, `CLAUDE.md`.
- Live demo link (invented cases only).
- Evaluation report in the repo (`docs/evaluation.md`).
- Resume bullet (fill with measured numbers):
  *"Built SanRaksha 2.0, a Hindi voice decision-support system for ASHA workers with a cited rule engine; X% danger-sign recall on N scripted cases, Y% WER (Whisper <size>), p95 latency Z s; deployed at [link]."*
