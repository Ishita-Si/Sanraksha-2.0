from pathlib import Path

import pytest

from sanraksha.rules.loader import load_ruleset

FIXTURE = Path(__file__).parent / "fixtures" / "rules_test.yaml"


@pytest.fixture(scope="session")
def ruleset():
    return load_ruleset([FIXTURE])
