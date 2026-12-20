# DECISIONS

One entry per decision: chose X over Y because Z. Entries are not deleted; a replaced one is marked
"superseded by D-0xx". Undecided questions are listed at the end.

## D-001: YAML rules + declarative conditions instead of Python code or LLM
Rules are data so they can be reviewed by a non-programmer, versioned, cited, and tested. No `eval`.

## D-002: Three-valued logic (true / false / cannot-tell) in the rule engine
An unknown value (e.g. BP not measured) must never count as "normal". `not(unknown)` stays unknown.
Rules that cannot be evaluated report their `requires` fields as missing, giving INSUFFICIENT_INFO
plus a follow-up question, unless some other rule fired.

## D-003: A fired rule never hides missing fields
If a danger rule fires, the decision is still the highest severity (fail toward referral), but
`missing_critical_fields` is still reported so the UI can ask.

## D-004: Conflicting present/absent => present, plus an uncertainty note
Recall-first for danger signs.

## D-005: Trimester boundaries are conventional (<14, 14-27, 28+)
Derived field with provenance. Confirm against the chosen guideline when SOURCES.md is filled.

## D-006: Loader refuses `<<placeholder>>` values and empty rule sets
Prevents shipping unsourced thresholds by accident. The template is `rules/vitals.yaml.example`.

## D-007: "ना" is not a negation token; "पर/par/परंतु" end a negation clause
"बुखार है ना" ("it's fever, isn't it") must not become absent. Found by the hard-case set: "बुखार तो नहीं है
पर पैरों में सूजन है" lost the swelling because negation leaked across "पर". Fixed and covered by a
regression test. NOTE: this was found on a held-out case, so that split is no longer untouched; add fresh
volunteer-spoken cases for the final numbers.

## D-008: A danger sign not mentioned is "unknown", and MONITOR needs every sign explicitly absent
Rules list their symptom in `requires`; unknown => INSUFFICIENT_INFO plus a follow-up question. The tool
never says "monitor" just because the worker did not mention something.
Since 2026-12-21 the loader rejects any rule whose `when` uses a name missing from `requires`.

## D-009: Union extractor: present > absent > unknown; an LLM "absent" needs verbatim evidence
Recall-first. An ungrounded LLM "absent" is downgraded to unknown and logged as uncertainty.

## D-010: Only the six SRC3 danger signs are encoded; BP and other thresholds are NOT
They could not be verified from the official PDFs in this build (sites blocked automated access).
`rules/vitals.yaml.example` is a template. Add rules only by copying value + page from SRC1/SRC2/SRC4.

## D-011: Rate limiting is in-memory, per IP, per process
Enough for a demo. Put a real limiter or the host's WAF in front for any public deployment.
**Gap (2026-12-21):** it covers only the API. The UI does not go through the API (D-013). Behind a proxy, all users may
share one IP and therefore one limit.

> D-012 to D-016 were written on 2026-12-21 from the existing code. The *what* is verified; the *because* is inferred,
> so correct it if the real reason was different.

## D-012: Negation applies to the whole clause, not a fixed word window (superseded by D-017)
Chosen over a word window because Hindi puts the negation after the symptom at varying distances, and one negation can
cover a list ("बुखार या दौरा नहीं है"). Clauses end at punctuation or a conjunction.
**Problem:** it assumes punctuation, which ASR often omits. "खून आ रहा है बुखार नहीं है" marks bleeding absent, and the
decision can become `MONITOR`. It also misreads "खून बंद नहीं हो रहा" (the bleeding is not stopping) as no bleeding.
Both are silent misses.

## D-013: The Streamlit UI calls `Pipeline` in-process instead of over HTTP
Simpler than running the API for a local demo: one process, no client code. The API and the UI share the same pipeline, so
decisions match. **Cost:** the API's rate limit and upload cap do not protect the UI, and the two Docker services each load
their own Whisper model. Revisit before any public deployment.

## D-014: Unclear audio is never assessed automatically
Chosen over assessing with a warning, because a misheard negation changes the decision. `/assess-audio` returns
`needs_confirmation` with the transcript and no assessment. The thresholds in `asr/engine.py` (log-probability -1.0,
no-speech 0.6) are untuned starting values.

## D-015: The LLM is optional, reached through any OpenAI-compatible endpoint, with no SDK
Plain `urllib` and three environment variables, so the provider or the planned gateway can change without code changes.
Invalid output is retried once; a network error or timeout is not retried. Either way the pipeline falls back to
Extractor A and records `extractor_b_unavailable`. **Cost:** when enabled, the text goes to that provider.

## D-016: An LLM "present" is accepted without verbatim evidence
Unlike "absent" (D-009). A made-up "present" causes a false alarm, which is the safer error; a made-up "absent" hides a
danger sign. The false-alarm cost has not been measured.

## D-017: A negation counts only when known filler words link it to the symptom (replaces D-012)
`nlp/negation.py`. A Hindi negation applies to the symptom before it, an English one to the symptom after it, and only if
every word between them is on a short filler list. Chosen over a distance window or a parser because it fails safely: any
word it does not know breaks the link and leaves the symptom *present*. "या"/"or" lists share one negation. Verbs such as
बंद, रुक, उतर, कम or सहन next to the negation mean the symptom continues. "अब है" after a denial means it is true now.
"और" and "पर" end a clause only after a verb, so "पेट पर दर्द" and "पेट और कमर में दर्द" stay whole.
**Cost:** more false alarms on unusual denials: "बुखार और सूजन नहीं है" keeps the fever present. The worker can correct it
in the checklist (D-018). Add a filler word only with a test showing it cannot hide a symptom.

## D-018: The worker confirms every sign, and the rule engine decides again
After a check the UI shows each sign as Yes / No / Don't know, filled in from what was heard. Changing one re-runs
`Pipeline.assess_facts`; the UI never sets a decision. This catches ASR and extraction errors and answers the follow-up
questions in one place. A worker may change "present" to "absent", since they are with the patient; the change is recorded
in `uncertainty`. Editing the text removes the old result, so a result never sits beside text it was not made from.

## D-019: `av` is limited to versions below 17
faster-whisper 1.2.1 fails on the `av` 19.1.0 that pip installed: every transcription raised a `TypeError`. 16.1.0 works.
The fake engine in the tests hid this, so `test_installed_audio_decoder_works` now decodes real bytes when Whisper is
installed. Lift the limit when a newer faster-whisper supports it.

## Open decisions

| # | Question | Current default | What settles it |
|---|---|---|---|
| O-2 | Which Whisper size? | `small`, unmeasured | WER and CPU latency on recordings |
| O-3 | Union, or Extractor A alone? | Union when an LLM is configured | Recall gained vs extra false alarms |
| O-4 | Keep the domain vocabulary prompt? | On, unmeasured | WER with and without it |
| O-5 | Who reviews the rules? | Nobody yet | Owner to find an ANM, nurse or medical student |
| O-6 | Demo host and daily cap? | None | Cost, and memory needed by the chosen model |
| O-7 | Which license? | None | Owner, after agreeing name and credits with the original team |
| O-8 | Should any sign be `REFER_SOON`? | All six are `REFER_NOW` | Source wording and the reviewer |
