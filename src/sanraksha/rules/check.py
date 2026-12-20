"""`python -m sanraksha.rules.check` : validate rule files and run their embedded tests."""
from __future__ import annotations

import sys
from pathlib import Path

from .loader import RuleLoadError, load_dir
from .testing import run_rule_tests

RULES_DIR = Path(__file__).parent


def main() -> int:
    if not list(RULES_DIR.glob("*.yaml")):
        print("No rule files yet (only the .example template). Fill SOURCES.md first.")
        return 0
    try:
        rs = load_dir(RULES_DIR)
    except RuleLoadError as e:
        print(f"RULES INVALID: {e}")
        return 1
    failures = run_rule_tests(rs)
    for f in failures:
        print("FAIL", f)
    print(f"rules_version={rs.rules_version} rules={len(rs.rules)} failures={len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
