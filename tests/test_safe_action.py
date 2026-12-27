"""The helper stops repeats, except in the one gap it cannot close."""

from pathlib import Path

from crashlab.ledger import Ledger
from crashlab.runner import run_cases
from crashlab.safe_action import run_once


def test_second_call_returns_the_saved_result(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.db")
    calls: list[int] = []

    def action() -> str:
        calls.append(1)
        return f"result {len(calls)}"

    assert [run_once(ledger, "k", action), run_once(ledger, "k", action)] == ["result 1"] * 2
    assert run_once(ledger, "other", action) == "result 2"


def test_helper_in_a_real_crash() -> None:
    after, gap = run_cases(
        [
            ("strands-snapshot", "three_steps", "c:after", "SIGKILL"),
            ("strands-snapshot", "three_steps", "c:gap", "SIGKILL"),
        ],
        safe=True,
    )
    assert after["counts"] == {"a": 1, "b": 1, "c": 1}
    assert gap["counts"] == {"a": 1, "b": 1, "c": 2}
