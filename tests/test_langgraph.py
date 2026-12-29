"""The LangGraph adapter, at the kill points that tell its two setups apart."""

import pytest

from crashlab.cases import SETUPS
from crashlab.runner import run_cases

EXPECTED = {
    ("langgraph-default", "three_steps", "b:before", "SIGKILL"): {"a": 1, "b": 1, "c": 1},
    ("langgraph-default", "three_steps", "b:saved", "SIGKILL"): {"a": 1, "b": 1, "c": 1},
    # Nothing is saved until the whole call ends, so every step runs again.
    ("langgraph-exit", "three_steps", "b:saved", "SIGKILL"): {"a": 2, "b": 2, "c": 1},
    # A finished branch is saved while the other one is still running.
    ("langgraph-default", "parallel", "slow:after", "SIGKILL"): {
        "a": 1, "fast": 1, "slow": 2, "join": 1},
    ("langgraph-default", "killed_twice", "b:after+b:after", "SIGKILL"): {"a": 1, "b": 3, "c": 1},
}


@pytest.fixture(scope="module")
def results() -> dict[tuple[str, ...], dict]:
    cases = list(EXPECTED)
    return dict(zip(cases, run_cases(cases), strict=True))


@pytest.mark.parametrize("case", EXPECTED, ids="-".join)
def test_counts(case: tuple[str, ...], results: dict) -> None:
    assert results[case]["counts"] == EXPECTED[case]
    assert results[case]["resume_error"] == ""


def test_the_saved_grid_has_no_langgraph_in_it() -> None:
    """The README's numbers come from the grid, so adding a setup must not change it."""
    assert not [s for setups in SETUPS.values() for s in setups if s.startswith("langgraph")]
