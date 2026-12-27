"""Scenario 1 must reproduce the counts measured on 27 December 2026."""

from crashlab.__main__ import KNOWN
from crashlab.runner import run_cases


def test_known_table() -> None:
    cases = run_cases([(setup, "three_steps", "c:after") for setup in KNOWN])
    assert {case["setup"]: case["counts"] for case in cases} == KNOWN
