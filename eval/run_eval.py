"""Evaluation harness. `python eval/run_eval.py` (or `make eval`) -> docs/evaluation.md.

Modes:  --extractor a   (default; no network)
        --extractor b   (LLM only; needs SANRAKSHA_LLM_* env vars)
        --extractor union
Audio (optional): put NAME.wav + NAME.txt (reference transcript) in eval/audio/ and pass
--audio to compute WER/CER and end-to-end latency for the chosen --whisper-model.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sanraksha.core.schemas import CaseFacts, State
from sanraksha.extract.extractor_b import LLMConfig
from sanraksha.pipeline import Pipeline, load_rules

DECISIONS = ["REFER_NOW", "REFER_SOON", "MONITOR", "INSUFFICIENT_INFO"]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def edit_distance(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def fact_items(facts: CaseFacts) -> set[tuple]:
    items: set[tuple] = set()
    for s in facts.symptoms:
        if s.state != State.UNKNOWN:
            items.add(("sym", s.name, s.state.value))
    if facts.gestational_weeks.value is not None:
        items.add(("weeks", facts.gestational_weeks.value))
    sy, di = facts.vitals.get("bp_systolic"), facts.vitals.get("bp_diastolic")
    if sy and di and sy.value is not None and di.value is not None:
        items.add(("bp", sy.value, di.value))
    return items


def expected_items(e: dict) -> set[tuple]:
    items = {("sym", n, s) for n, s in e["symptoms"].items()}
    if e.get("weeks") is not None:
        items.add(("weeks", float(e["weeks"])))
    if e.get("bp"):
        items.add(("bp", float(e["bp"][0]), float(e["bp"][1])))
    return items


def run_text(pipe: Pipeline, cases: list[dict], mode: str) -> dict:
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        if mode == "a":
            facts, used = pipe.extractor_a.extract(c["text"]), ["a"]
        elif mode == "b":
            facts, used = pipe.extractor_b.extract(c["text"]), ["b"]  # type: ignore[union-attr]
        else:
            facts, used = pipe.extract(c["text"], use_llm=True)
        res = pipe.assess_facts(facts, c["text"], used)
        ms = (time.perf_counter() - t0) * 1000
        rows.append({"case": c, "facts": facts, "res": res, "ms": ms})
    return {"rows": rows}


def summarise(rows: list[dict], title: str) -> list[str]:
    out = [f"### {title} (n={len(rows)})", ""]
    if not rows:
        return out + ["_no cases_", ""]
    # decision accuracy + confusion
    conf: dict[tuple, int] = Counter()
    correct = 0
    for r in rows:
        exp, got = r["case"]["expected"]["decision"], r["res"].assessment.decision.value
        conf[(exp, got)] += 1
        correct += exp == got
    lo, hi = wilson(correct, len(rows))
    out += [f"Decision accuracy: **{pct(correct / len(rows))}** ({correct}/{len(rows)}, "
            f"95% CI {pct(lo)}-{pct(hi)})", ""]
    out += ["Confusion matrix (rows = expected, columns = predicted):", "",
            "| expected \\ predicted | " + " | ".join(DECISIONS) + " |",
            "|---|" + "---|" * len(DECISIONS)]
    for e in DECISIONS:
        out.append(f"| {e} | " + " | ".join(str(conf[(e, g)]) for g in DECISIONS) + " |")
    out.append("")

    # danger-sign recall per sign
    per: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    silent_misses = []
    for r in rows:
        e = r["case"]["expected"]
        fired = {f.name for f in r["res"].assessment.fired_rules}
        for n, s in e["symptoms"].items():
            if s == "present":
                per[n][1] += 1
                rule_name = "excessive_leg_swelling" if n == "leg_swelling" else n
                per[n][0] += rule_name in fired
        if e["decision"] == "REFER_NOW" and r["res"].assessment.decision.value != "REFER_NOW":
            silent_misses.append(r["case"]["id"])
    out += ["Danger-sign recall (end to end), per sign:", "",
            "| sign | recall | k/n | 95% CI (Wilson) |", "|---|---|---|---|"]
    tk = tn = 0
    for n in sorted(per):
        k, m = per[n]
        tk, tn = tk + k, tn + m
        lo, hi = wilson(k, m)
        out.append(f"| {n} | {pct(k / m)} | {k}/{m} | {pct(lo)}-{pct(hi)} |")
    if tn:
        lo, hi = wilson(tk, tn)
        out.append(f"| **all signs** | **{pct(tk / tn)}** | {tk}/{tn} | {pct(lo)}-{pct(hi)} |")
    out += ["", f"Silent misses on cases expecting REFER_NOW: **{len(silent_misses)}** "
            f"{silent_misses if silent_misses else ''}", ""]

    # false alarms: expected non-referral but REFER_NOW
    neg = [r for r in rows if r["case"]["expected"]["decision"] != "REFER_NOW"]
    fa = [r["case"]["id"] for r in neg if r["res"].assessment.decision.value == "REFER_NOW"]
    if neg:
        lo, hi = wilson(len(fa), len(neg))
        out.append(f"False-alarm rate (non-referral cases flagged REFER_NOW): "
                   f"**{pct(len(fa) / len(neg))}** ({len(fa)}/{len(neg)}, 95% CI {pct(lo)}-{pct(hi)}) "
                   f"{fa if fa else ''}")
        out.append("")

    # extraction P/R/F1
    tp = fp = fn = 0
    for r in rows:
        got, exp = fact_items(r["facts"]), expected_items(r["case"]["expected"])
        tp += len(got & exp)
        fp += len(got - exp)
        fn += len(exp - got)
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
    out += [f"Field extraction (symptom states, weeks, BP): precision {pct(p)}, recall {pct(rc)}, "
            f"F1 {pct(f1)} (tp={tp}, fp={fp}, fn={fn})", ""]

    ms = sorted(r["ms"] for r in rows)
    p95 = ms[min(len(ms) - 1, int(0.95 * len(ms)))]
    out += [f"Text-pipeline latency: p50 {statistics.median(ms):.2f} ms, p95 {p95:.2f} ms", ""]
    return out


def failures_section(rows: list[dict]) -> list[str]:
    bad = [r for r in rows if r["case"]["expected"]["decision"] != r["res"].assessment.decision.value
           or fact_items(r["facts"]) != expected_items(r["case"]["expected"])]
    out = ["## Error analysis: cases where decision or extracted facts differ from ground truth", ""]
    if not bad:
        return out + ["None.", ""]
    out += ["| id | split | kind | text | expected | got |", "|---|---|---|---|---|---|"]
    for r in bad[:60]:
        c = r["case"]
        got = sorted(map(str, fact_items(r["facts"])))
        out.append(f"| {c['id']} | {c['split']} | {c['kind']} | {c['text']} | "
                   f"{c['expected']['decision']} {sorted(map(str, expected_items(c['expected'])))} | "
                   f"{r['res'].assessment.decision.value} {got} |")
    return out + [""]


def run_audio(pipe: Pipeline, audio_dir: Path, model: str) -> list[str]:
    from sanraksha.asr.engine import FasterWhisperEngine
    files = sorted(audio_dir.glob("*.wav"))
    if not files:
        return ["_No audio in eval/audio/ (add NAME.wav + NAME.txt)._", ""]
    pipe.asr = FasterWhisperEngine(model)
    werr = wn = cerr = cn = 0
    lat = []
    for f in files:
        ref = f.with_suffix(".txt").read_text(encoding="utf-8").strip()
        t0 = time.perf_counter()
        t, _ = pipe.transcribe(f.read_bytes())
        lat.append(time.perf_counter() - t0)
        hyp = t.text
        rw, hw = ref.split(), hyp.split()
        werr += edit_distance(rw, hw)
        wn += len(rw)
        cerr += edit_distance(list(ref), list(hyp))
        cn += len(ref)
    lat.sort()
    return [f"### ASR (faster-whisper `{model}`, n={len(files)} recordings)", "",
            f"WER {pct(werr / wn)}, CER {pct(cerr / cn)}, latency p50 {statistics.median(lat):.2f} s, "
            f"p95 {lat[min(len(lat) - 1, int(0.95 * len(lat)))]:.2f} s", ""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extractor", choices=["a", "b", "union"], default="a")
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--out", default=str(ROOT / "docs" / "evaluation.md"))
    args = ap.parse_args()

    cases_path = ROOT / "eval" / "cases" / "cases.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line]
    llm = LLMConfig.from_env() if args.extractor != "a" else None
    if args.extractor != "a" and llm is None:
        print("Set SANRAKSHA_LLM_BASE_URL / SANRAKSHA_LLM_MODEL to evaluate the LLM extractor.")
        return 2
    pipe = Pipeline(load_rules(), llm=llm)
    rows = run_text(pipe, cases, args.extractor)["rows"]

    lines = ["# Evaluation report", "",
             "> Prototype evaluation on **scripted, templated cases**, not clinical validation. "
             "Small n: read the confidence intervals. Regenerate with `make eval`.", "",
             f"- Rules version: `{pipe.ruleset.rules_version}` ({len(pipe.ruleset.rules)} rules)",
             f"- Extractor: `{args.extractor}`",
             f"- Cases: {len(cases)} (dev {sum(c['split'] == 'dev' for c in cases)}, "
             f"held-out {sum(c['split'] == 'held_out' for c in cases)}). "
             "Tune the lexicon on **dev only**; report held-out as the honest number.", "",
             "## Results", ""]
    lines += summarise(rows, "All cases")
    lines += summarise([r for r in rows if r["case"]["split"] == "dev"], "Dev split")
    lines += summarise([r for r in rows if r["case"]["split"] == "held_out"], "Held-out split")
    lines += ["## Negation torture set", ""]
    lines += summarise([r for r in rows if r["case"]["kind"] == "negation"], "Negated single signs")
    lines += ["## Unpunctuated and continuing-symptom sets (plan.md B1, B2)", ""]
    lines += summarise([r for r in rows if r["case"]["kind"] in ("unpunctuated", "continuing")],
                       "No punctuation, or 'not stopping' phrasing")
    if args.audio:
        lines += ["## ASR", ""] + run_audio(pipe, ROOT / "eval" / "audio", args.whisper_model)
    lines += failures_section(rows)
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
