import random
from pathlib import Path

import pytest

from sanraksha.core.case import build_case
from sanraksha.core.schemas import (
    SEVERITY_RANK,
    CaseFacts,
    Decision,
    FieldFact,
    State,
    SymptomFact,
)
from sanraksha.rules.conditions import evaluate_condition, validate_condition
from sanraksha.rules.evaluator import evaluate
from sanraksha.rules.loader import RuleLoadError, load_dir, load_ruleset
from sanraksha.rules.testing import run_rule_tests

RULES_DIR = Path(__file__).parents[1] / "src" / "sanraksha" / "rules"


def facts(weeks=None, sys=None, dia=None, **symptoms):
    return CaseFacts(
        gestational_weeks=FieldFact(value=weeks),
        vitals={"bp_systolic": FieldFact(value=sys), "bp_diastolic": FieldFact(value=dia)},
        symptoms=[SymptomFact(name=n, state=State(s)) for n, s in symptoms.items()],
    )


def run(ruleset, **kw):
    return evaluate(build_case(facts(**kw)), ruleset)


# ---------- embedded per-rule tests (the CI rule-coverage gate) ----------
def test_embedded_rule_tests_pass(ruleset):
    assert run_rule_tests(ruleset) == []


def test_production_rules_valid_and_tested():
    files = list(RULES_DIR.glob("*.yaml"))
    if not files:
        pytest.skip("no production rule files yet")
    assert run_rule_tests(load_dir(RULES_DIR)) == []


# ---------- aggregation ----------
def test_danger_symptom_fires_refer_now(ruleset):
    a = run(ruleset, vaginal_bleeding="present", weeks=20, sys=100, dia=70)
    assert a.decision == Decision.REFER_NOW
    assert a.fired_rules[0].id == "T-001"
    assert a.fired_rules[0].source.doc.startswith("TEST FIXTURE")


def test_negated_symptom_does_not_fire(ruleset):
    a = run(ruleset, vaginal_bleeding="absent", weeks=20, sys=100, dia=70)
    assert a.decision == Decision.MONITOR and a.fired_rules == []


def test_missing_critical_gives_insufficient_info_with_followup(ruleset):
    a = run(ruleset, vaginal_bleeding="absent", weeks=20)
    assert a.decision == Decision.INSUFFICIENT_INFO
    assert set(a.missing_critical_fields) == {"bp_systolic", "bp_diastolic"}
    assert a.follow_up_questions and a.follow_up_questions[0].hi


def test_unknown_symptom_is_never_treated_as_absent(ruleset):
    a = run(ruleset, weeks=20, sys=100, dia=70)  # bleeding never mentioned
    assert a.decision == Decision.INSUFFICIENT_INFO
    assert a.missing_critical_fields == ["vaginal_bleeding"] and a.fired_rules == []


def test_one_known_high_bp_fires_even_if_other_value_missing(ruleset):
    a = run(ruleset, weeks=20, sys=210)  # diastolic unknown
    assert a.decision == Decision.REFER_NOW


def test_known_low_one_side_unknown_other_is_insufficient(ruleset):
    a = run(ruleset, vaginal_bleeding="absent", weeks=20, sys=100)
    assert a.decision == Decision.INSUFFICIENT_INFO
    assert a.missing_critical_fields == ["bp_diastolic"]


def test_highest_severity_wins_and_all_fired_listed(ruleset):
    a = run(ruleset, vaginal_bleeding="present", severe_headache="present", weeks=30, sys=100, dia=70)
    assert a.decision == Decision.REFER_NOW
    assert [r.id for r in a.fired_rules] == ["T-001", "T-003"]


def test_fired_rule_does_not_hide_missing_fields(ruleset):
    a = run(ruleset, vaginal_bleeding="present", weeks=20)
    assert a.decision == Decision.REFER_NOW
    assert "bp_systolic" in a.missing_critical_fields


def test_trimester_derived_and_missing_weeks_blocks_t003(ruleset):
    a = run(ruleset, vaginal_bleeding="absent", severe_headache="present", sys=100, dia=70)  # weeks unknown
    assert a.decision == Decision.INSUFFICIENT_INFO
    assert a.missing_critical_fields == ["trimester"]


def test_conflicting_present_absent_resolves_to_present():
    f = CaseFacts(symptoms=[
        SymptomFact(name="vaginal_bleeding", state=State.ABSENT),
        SymptomFact(name="vaginal_bleeding", state=State.PRESENT),
    ])
    case = build_case(f)
    assert case.symptoms["vaginal_bleeding"] == State.PRESENT
    assert case.uncertainty


# ---------- property: more facts never lower a referral ----------
def test_adding_facts_never_lowers_severity(ruleset):
    rng = random.Random(0)
    names = ["vaginal_bleeding", "severe_headache", "unrelated_symptom"]
    for _ in range(300):
        base = facts(weeks=rng.choice([None, 10, 20, 30]), sys=rng.choice([None, 100, 210]),
                     dia=rng.choice([None, 70, 160]),
                     **{n: rng.choice(["present", "absent", "unknown"]) for n in names
                        if rng.random() < 0.7})
        a0 = evaluate(build_case(base), ruleset)
        # add an extra, different symptom fact; must not reduce any fired severity
        extra = base.model_copy(deep=True)
        extra.symptoms.append(SymptomFact(name="unrelated_symptom",
                                          state=rng.choice([State.PRESENT, State.ABSENT])))
        a1 = evaluate(build_case(extra), ruleset)
        r0 = SEVERITY_RANK.get(a0.decision, 0)
        r1 = SEVERITY_RANK.get(a1.decision, 0)
        if r0 >= SEVERITY_RANK[Decision.REFER_SOON]:
            assert r1 >= r0


# ---------- condition language ----------
def test_not_of_unknown_stays_unknown():
    case = build_case(facts())
    cond = {"not": {"field": "bp_systolic", "op": ">=", "value": 1}}
    assert evaluate_condition(cond, case) is None


@pytest.mark.parametrize("bad", [
    {"foo": 1}, {"all": []}, {"field": "x", "op": "~", "value": 1},
    {"field": "x", "op": ">=", "value": "high"},
    {"symptom": {"name": "a", "state": "maybe"}}, "not a dict",
])
def test_malformed_conditions_rejected(bad):
    with pytest.raises(ValueError):
        validate_condition(bad)


# ---------- loader refuses bad rule files ----------
def _write(tmp_path, body):
    p = tmp_path / "r.yaml"
    p.write_text(body, encoding="utf-8")
    return p


GOOD_RULE = """
  - id: X-1
    name: x
    severity: REFER_NOW
    when: {symptom: {name: s, state: present}}
    requires: [s]
    source: {ref: S, page: "1"}
    rationale: {hi: "क", en: "a"}
    tests: {positive: ["s=present"], negative: ["s=absent"]}
"""
HEAD = 'rules_version: 1\nsources: [{id: S, title: t, url: u}]\nrules:\n'


def test_loader_accepts_good_rule(tmp_path):
    assert load_ruleset([_write(tmp_path, HEAD + GOOD_RULE)]).rules[0].id == "X-1"


@pytest.mark.parametrize("mutate", [
    lambda s: s.replace('    source: {ref: S, page: "1"}\n', ""),               # no source
    lambda s: s.replace(', en: "a"', ""),                                       # missing en
    lambda s: s.replace('negative: ["s=absent"]', "negative: []"),             # no negative test
    lambda s: s.replace('positive: ["s=present"]', "positive: []"),            # no positive test
    lambda s: s.replace("ref: S", "ref: NOPE"),                                 # unknown source
    lambda s: s.replace("REFER_NOW", "INSUFFICIENT_INFO"),                      # bad severity
])
def test_loader_rejects_invalid(tmp_path, mutate):
    body = mutate(HEAD + GOOD_RULE)
    with pytest.raises(RuleLoadError):
        load_ruleset([_write(tmp_path, body)])


def test_loader_rejects_condition_name_missing_from_requires(tmp_path):
    """Otherwise an unknown sign could end as MONITOR (DECISIONS.md D-008)."""
    body = (HEAD + GOOD_RULE).replace("    requires: [s]\n", "")
    with pytest.raises(RuleLoadError, match="requires"):
        load_ruleset([_write(tmp_path, body)])


def test_loader_rejects_duplicate_ids(tmp_path):
    with pytest.raises(RuleLoadError):
        load_ruleset([_write(tmp_path, HEAD + GOOD_RULE + GOOD_RULE)])


def test_loader_rejects_unfilled_placeholders(tmp_path):
    body = (HEAD + GOOD_RULE).replace('page: "1"', 'page: "<<n>>"')
    with pytest.raises(RuleLoadError):
        load_ruleset([_write(tmp_path, body)])


def test_empty_ruleset_refused():
    with pytest.raises(RuleLoadError):
        load_ruleset([])
