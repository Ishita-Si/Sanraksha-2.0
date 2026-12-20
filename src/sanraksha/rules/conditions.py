"""Tiny declarative condition language. No eval/exec anywhere.

Condition forms (exactly one key each):
  {"all": [cond, ...]}   {"any": [cond, ...]}   {"not": cond}
  {"symptom": {"name": str, "state": "present|absent|unknown"}}
  {"field": str, "op": ">=|>|<=|<|==|!=", "value": number}

Evaluation uses three-valued logic (True / False / None=cannot tell), so an unknown
BP never counts as "normal" and `not` of an unknown stays unknown.
"""
from __future__ import annotations

import operator
from typing import Any

from sanraksha.core.case import Case
from sanraksha.core.schemas import State

OPS = {
    ">=": operator.ge, ">": operator.gt, "<=": operator.le,
    "<": operator.lt, "==": operator.eq, "!=": operator.ne,
}


def validate_condition(cond: Any) -> tuple[set[str], set[str]]:
    """Raise ValueError if malformed. Returns (field names, symptom names) referenced."""
    if not isinstance(cond, dict):
        raise ValueError(f"condition must be a mapping, got {type(cond).__name__}")  # noqa: TRY004
    if "symptom" in cond:
        if set(cond) != {"symptom"}:
            raise ValueError(f"unexpected keys next to 'symptom': {sorted(cond)}")
        s = cond["symptom"]
        if not isinstance(s, dict) or set(s) != {"name", "state"}:
            raise ValueError("symptom condition needs exactly {name, state}")
        if s["state"] not in {x.value for x in State}:
            raise ValueError(f"bad symptom state: {s['state']!r}")
        return set(), {s["name"]}
    if "field" in cond:
        if set(cond) != {"field", "op", "value"}:
            raise ValueError("field condition needs exactly {field, op, value}")
        if cond["op"] not in OPS:
            raise ValueError(f"unknown operator {cond['op']!r}")
        if isinstance(cond["value"], bool) or not isinstance(cond["value"], (int, float)):
            raise ValueError(f"field value must be a number, got {cond['value']!r}")
        return {cond["field"]}, set()
    if set(cond) in ({"all"}, {"any"}):
        key = next(iter(cond))
        items = cond[key]
        if not isinstance(items, list) or not items:
            raise ValueError(f"'{key}' needs a non-empty list")
        fields: set[str] = set()
        symptoms: set[str] = set()
        for item in items:
            f, s = validate_condition(item)
            fields |= f
            symptoms |= s
        return fields, symptoms
    if set(cond) == {"not"}:
        return validate_condition(cond["not"])
    raise ValueError(f"unrecognised condition keys: {sorted(cond)}")


def evaluate_condition(cond: dict, case: Case) -> bool | None:
    if "symptom" in cond:
        actual = case.get_symptom(cond["symptom"]["name"])
        wanted = State(cond["symptom"]["state"])
        if actual == wanted:
            return True
        if actual == State.UNKNOWN and wanted != State.UNKNOWN:
            return None
        return False
    if "field" in cond:
        actual_val = case.get_field(cond["field"])
        if actual_val is None:
            return None
        return OPS[cond["op"]](actual_val, cond["value"])
    if "all" in cond:
        results = [evaluate_condition(c, case) for c in cond["all"]]
        if any(r is False for r in results):
            return False
        return None if any(r is None for r in results) else True
    if "any" in cond:
        results = [evaluate_condition(c, case) for c in cond["any"]]
        if any(r is True for r in results):
            return True
        return None if any(r is None for r in results) else False
    if "not" in cond:
        r = evaluate_condition(cond["not"], case)
        return None if r is None else (not r)
    raise ValueError(f"unrecognised condition: {cond}")
