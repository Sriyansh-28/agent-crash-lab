"""One or two telling cases from each scenario. The full grid is in results/."""

import pytest

from crashlab.cases import SETUPS, STEPS, grid
from crashlab.report import load_cases
from crashlab.runner import run_cases

EXPECTED = {
    # The worker thread finishes the action after SIGTERM, so "before" repeats too.
    ("crewai-default", "three_steps", "b:before", "SIGKILL"): {"a": 1, "b": 1, "c": 1},
    ("crewai-default", "three_steps", "b:before", "SIGTERM"): {"a": 1, "b": 2, "c": 1},
    # The recommended Strands manager saves only when the whole call ends.
    ("strands-snapshot", "three_steps", "c:after", "SIGKILL"): {"a": 2, "b": 2, "c": 2},
    ("crewai-default", "parallel", "slow:after", "SIGKILL"): {
        "a": 1, "fast": 1, "slow": 2, "join": 1},
    ("strands-file", "parallel", "slow:after", "SIGKILL"): {
        "a": 1, "fast": 1, "slow": 2, "join": 1},
    ("strands-file", "parallel", "fast:saved", "SIGKILL"): {
        "a": 1, "fast": 1, "slow": 1, "join": 1},
    ("crewai-default", "crew_tools", "b:after", "SIGKILL"): {"a": 1, "b": 2, "c": 1},
    # The fast tool had finished, but its result is saved only with the slow one.
    ("strands-file", "two_tools", "slow:before", "SIGKILL"): {"fast": 2, "slow": 1},
    ("crewai-default", "approval", "ask:saved", "SIGKILL"): {"draft": 1, "ask": 1, "send": 1},
    ("strands-file", "approval", "ask:saved", "SIGKILL"): {"draft": 1, "ask": 2, "send": 1},
    ("crewai-all-events", "approval", "ask:before", "SIGKILL"): {"draft": 2, "ask": 1, "send": 1},
    ("strands-file", "approval", "send:saved", "SIGKILL"): {"draft": 1, "ask": 2, "send": 1},
    ("strands-file", "killed_twice", "b:after+b:after", "SIGKILL"): {"a": 1, "b": 3, "c": 1},
    ("crewai-default-sqlite", "storage", "c:after", "SIGKILL"): {"a": 1, "b": 1, "c": 2},
}


@pytest.fixture(scope="module")
def results() -> dict[tuple[str, ...], dict]:
    cases = list(EXPECTED)
    return dict(zip(cases, run_cases(cases), strict=True))


@pytest.mark.parametrize("case", EXPECTED, ids="-".join)
def test_counts(case: tuple[str, ...], results: dict) -> None:
    assert results[case]["counts"] == EXPECTED[case]


def test_every_resume_finished(results: dict) -> None:
    assert [case for case, result in results.items() if result["resume_error"]] == []


def test_documented_repeat_is_not_called_a_bug(results: dict) -> None:
    case = results[("strands-file", "approval", "ask:saved", "SIGKILL")]
    assert case["verdicts"] == {"draft": "once", "ask": "documented", "send": "once"}


def test_grid_covers_every_kill_point() -> None:
    assert SETUPS.keys() == STEPS.keys()
    assert len(grid("three_steps")) == 5 * 2 * 3 * 3  # setups, signals, steps, points


def test_pr_9844_draft_matches_its_results() -> None:
    """The draft says that only the step killed right after acting still repeats."""
    for case in load_cases("pr_9844_after"):
        step, point = case["crash_at"].split(":")
        repeated = [s for s, n in case["counts"].items() if n != 1]
        assert repeated == ([step] if point == "after" else [])
