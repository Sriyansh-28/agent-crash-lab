"""Scenario 1 must reproduce the counts measured on 27 December 2026."""

from crashlab.runner import run_cases

KNOWN = {
    "crewai-default": {"a": 1, "b": 1, "c": 2},
    "crewai-all-events": {"a": 2, "b": 2, "c": 2},
    "strands-file": {"a": 1, "b": 1, "c": 2},
}


def test_known_table() -> None:
    cases = run_cases([(setup, "three_steps", "c:after", "SIGKILL") for setup in KNOWN])
    assert {case["setup"]: case["counts"] for case in cases} == KNOWN
