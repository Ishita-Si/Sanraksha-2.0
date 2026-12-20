# Evaluation report

> Prototype evaluation on **scripted, templated cases**, not clinical validation. Small n: read the confidence intervals. Regenerate with `make eval`.

- Rules version: `0.1.0` (6 rules)
- Extractor: `a`
- Cases: 124 (dev 104, held-out 20). Tune the lexicon on **dev only**; report held-out as the honest number.

## Results

### All cases (n=124)

Decision accuracy: **100.0%** (124/124, 95% CI 97.0%-100.0%)

Confusion matrix (rows = expected, columns = predicted):

| expected \ predicted | REFER_NOW | REFER_SOON | MONITOR | INSUFFICIENT_INFO |
|---|---|---|---|---|
| REFER_NOW | 87 | 0 | 0 | 0 |
| REFER_SOON | 0 | 0 | 0 | 0 |
| MONITOR | 0 | 0 | 7 | 0 |
| INSUFFICIENT_INFO | 0 | 0 | 0 | 30 |

Danger-sign recall (end to end), per sign:

| sign | recall | k/n | 95% CI (Wilson) |
|---|---|---|---|
| convulsions | 100.0% | 14/14 | 78.5%-100.0% |
| fever | 100.0% | 16/16 | 80.6%-100.0% |
| generalised_weakness_breathlessness | 100.0% | 13/13 | 77.2%-100.0% |
| leg_swelling | 100.0% | 15/15 | 79.6%-100.0% |
| severe_abdominal_pain | 100.0% | 15/15 | 79.6%-100.0% |
| vaginal_bleeding | 100.0% | 18/18 | 82.4%-100.0% |
| **all signs** | **100.0%** | 91/91 | 95.9%-100.0% |

Silent misses on cases expecting REFER_NOW: **0** 

False-alarm rate (non-referral cases flagged REFER_NOW): **0.0%** (0/37, 95% CI 0.0%-9.4%) 

Field extraction (symptom states, weeks, BP): precision 100.0%, recall 100.0%, F1 100.0% (tp=287, fp=0, fn=0)

Text-pipeline latency: p50 0.66 ms, p95 1.82 ms

### Dev split (n=104)

Decision accuracy: **100.0%** (104/104, 95% CI 96.4%-100.0%)

Confusion matrix (rows = expected, columns = predicted):

| expected \ predicted | REFER_NOW | REFER_SOON | MONITOR | INSUFFICIENT_INFO |
|---|---|---|---|---|
| REFER_NOW | 76 | 0 | 0 | 0 |
| REFER_SOON | 0 | 0 | 0 | 0 |
| MONITOR | 0 | 0 | 5 | 0 |
| INSUFFICIENT_INFO | 0 | 0 | 0 | 23 |

Danger-sign recall (end to end), per sign:

| sign | recall | k/n | 95% CI (Wilson) |
|---|---|---|---|
| convulsions | 100.0% | 13/13 | 77.2%-100.0% |
| fever | 100.0% | 14/14 | 78.5%-100.0% |
| generalised_weakness_breathlessness | 100.0% | 11/11 | 74.1%-100.0% |
| leg_swelling | 100.0% | 13/13 | 77.2%-100.0% |
| severe_abdominal_pain | 100.0% | 13/13 | 77.2%-100.0% |
| vaginal_bleeding | 100.0% | 16/16 | 80.6%-100.0% |
| **all signs** | **100.0%** | 80/80 | 95.4%-100.0% |

Silent misses on cases expecting REFER_NOW: **0** 

False-alarm rate (non-referral cases flagged REFER_NOW): **0.0%** (0/28, 95% CI 0.0%-12.1%) 

Field extraction (symptom states, weeks, BP): precision 100.0%, recall 100.0%, F1 100.0% (tp=240, fp=0, fn=0)

Text-pipeline latency: p50 0.66 ms, p95 1.82 ms

### Held-out split (n=20)

Decision accuracy: **100.0%** (20/20, 95% CI 83.9%-100.0%)

Confusion matrix (rows = expected, columns = predicted):

| expected \ predicted | REFER_NOW | REFER_SOON | MONITOR | INSUFFICIENT_INFO |
|---|---|---|---|---|
| REFER_NOW | 11 | 0 | 0 | 0 |
| REFER_SOON | 0 | 0 | 0 | 0 |
| MONITOR | 0 | 0 | 2 | 0 |
| INSUFFICIENT_INFO | 0 | 0 | 0 | 7 |

Danger-sign recall (end to end), per sign:

| sign | recall | k/n | 95% CI (Wilson) |
|---|---|---|---|
| convulsions | 100.0% | 1/1 | 20.7%-100.0% |
| fever | 100.0% | 2/2 | 34.2%-100.0% |
| generalised_weakness_breathlessness | 100.0% | 2/2 | 34.2%-100.0% |
| leg_swelling | 100.0% | 2/2 | 34.2%-100.0% |
| severe_abdominal_pain | 100.0% | 2/2 | 34.2%-100.0% |
| vaginal_bleeding | 100.0% | 2/2 | 34.2%-100.0% |
| **all signs** | **100.0%** | 11/11 | 74.1%-100.0% |

Silent misses on cases expecting REFER_NOW: **0** 

False-alarm rate (non-referral cases flagged REFER_NOW): **0.0%** (0/9, 95% CI 0.0%-29.9%) 

Field extraction (symptom states, weeks, BP): precision 100.0%, recall 100.0%, F1 100.0% (tp=47, fp=0, fn=0)

Text-pipeline latency: p50 0.63 ms, p95 1.88 ms

## Negation torture set

### Negated single signs (n=18)

Decision accuracy: **100.0%** (18/18, 95% CI 82.4%-100.0%)

Confusion matrix (rows = expected, columns = predicted):

| expected \ predicted | REFER_NOW | REFER_SOON | MONITOR | INSUFFICIENT_INFO |
|---|---|---|---|---|
| REFER_NOW | 0 | 0 | 0 | 0 |
| REFER_SOON | 0 | 0 | 0 | 0 |
| MONITOR | 0 | 0 | 0 | 0 |
| INSUFFICIENT_INFO | 0 | 0 | 0 | 18 |

Danger-sign recall (end to end), per sign:

| sign | recall | k/n | 95% CI (Wilson) |
|---|---|---|---|

Silent misses on cases expecting REFER_NOW: **0** 

False-alarm rate (non-referral cases flagged REFER_NOW): **0.0%** (0/18, 95% CI 0.0%-17.6%) 

Field extraction (symptom states, weeks, BP): precision 100.0%, recall 100.0%, F1 100.0% (tp=18, fp=0, fn=0)

Text-pipeline latency: p50 0.47 ms, p95 0.66 ms

## Unpunctuated and continuing-symptom sets (plan.md B1, B2)

### No punctuation, or 'not stopping' phrasing (n=43)

Decision accuracy: **100.0%** (43/43, 95% CI 91.8%-100.0%)

Confusion matrix (rows = expected, columns = predicted):

| expected \ predicted | REFER_NOW | REFER_SOON | MONITOR | INSUFFICIENT_INFO |
|---|---|---|---|---|
| REFER_NOW | 42 | 0 | 0 | 0 |
| REFER_SOON | 0 | 0 | 0 | 0 |
| MONITOR | 0 | 0 | 1 | 0 |
| INSUFFICIENT_INFO | 0 | 0 | 0 | 0 |

Danger-sign recall (end to end), per sign:

| sign | recall | k/n | 95% CI (Wilson) |
|---|---|---|---|
| convulsions | 100.0% | 6/6 | 61.0%-100.0% |
| fever | 100.0% | 8/8 | 67.6%-100.0% |
| generalised_weakness_breathlessness | 100.0% | 6/6 | 61.0%-100.0% |
| leg_swelling | 100.0% | 7/7 | 64.6%-100.0% |
| severe_abdominal_pain | 100.0% | 7/7 | 64.6%-100.0% |
| vaginal_bleeding | 100.0% | 8/8 | 67.6%-100.0% |
| **all signs** | **100.0%** | 42/42 | 91.6%-100.0% |

Silent misses on cases expecting REFER_NOW: **0** 

False-alarm rate (non-referral cases flagged REFER_NOW): **0.0%** (0/1, 95% CI 0.0%-79.3%) 

Field extraction (symptom states, weeks, BP): precision 100.0%, recall 100.0%, F1 100.0% (tp=108, fp=0, fn=0)

Text-pipeline latency: p50 0.67 ms, p95 1.43 ms

## Error analysis: cases where decision or extracted facts differ from ground truth

None.

