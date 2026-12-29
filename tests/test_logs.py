"""Saved logs hold the framework's own words, are cut off by the kill, and never the truth."""

import json
from pathlib import Path

import pytest

from crashlab.runner import run_cases

# setup -> what its framework prints when step c starts, and when it has finished
WORDS = {
    "crewai-default": ('"type":"method_execution_started"', '"type":"method_execution_finished"'),
    "strands-file": ('"event": "BeforeToolCallEvent"', '"event": "AfterToolCallEvent"'),
    "langgraph-default": ("'type': 'task',", "'type': 'task_result'"),
}
EXPECTED = {"crewai-default": {"a": 1, "b": 1, "c": 2}, "strands-file": {"a": 1, "b": 1, "c": 2},
            "langgraph-default": {"a": 1, "b": 1, "c": 2}}


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[dict, Path]]:
    found = {}
    folders = {setup: tmp_path_factory.mktemp(setup) for setup in WORDS}
    for setup, folder in folders.items():
        run_cases([(setup, "three_steps", "c:after", "SIGKILL")], log_dir=folder)
        case = next(folder.glob("*/case.json"))
        found[setup] = json.loads(case.read_text()), case.parent
    return found


@pytest.mark.parametrize("setup", WORDS)
def test_counts_are_the_same_with_logs_on(setup: str, runs: dict) -> None:
    assert runs[setup][0]["counts"] == EXPECTED[setup]


@pytest.mark.parametrize("setup", WORDS)
def test_kill_cuts_the_first_log_and_not_the_second(setup: str, runs: dict) -> None:
    started, finished = WORDS[setup]
    first, second = (
        (runs[setup][1] / f"attempt-{n}.log").read_text("utf-8") for n in (0, 1)
    )
    # All three steps started. The last one never got to say that it finished.
    assert first.count(started) == 3 and first.count(finished) == 2
    # LangGraph may also announce b again without running it, so only count endings.
    assert second.count(finished) == 1


@pytest.mark.parametrize("setup", WORDS)
def test_log_does_not_say_where_it_was_killed(setup: str, runs: dict) -> None:
    for log in runs[setup][1].glob("*.log"):
        text = log.read_text("utf-8").lower()
        for word in ("c:after", "crash_at", "ledger", "sigkill"):
            assert word not in text
