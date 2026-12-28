"""The wording test's plumbing, checked with scripted models instead of a real one."""

import pytest

from crashlab.report import ROOT, wording_rows
from crashlab.scripted_model import ScriptedModel
from crashlab.wording import CONDITIONS, CURRENT, load, run_trial, wilson


class CallsTool(ScriptedModel):
    """Calls one tool with valid input, then stops."""

    async def stream(self, messages, *args, **kwargs):  # type: ignore[override]
        async for event in super().stream(messages, *args, **kwargs):
            delta = event.get("contentBlockDelta", {}).get("delta", {})
            if "toolUse" in delta:
                delta["toolUse"]["input"] = '{"order_id": 1000, "amount": 20}'
            yield event


def test_strands_still_uses_the_wording_we_call_current() -> None:
    from strands.tools._tool_helpers import generate_missing_tool_result_content

    result = generate_missing_tool_result_content(["x"])[0]["toolResult"]
    assert result["content"] == [{"text": CURRENT}] and result["status"] == "error"


@pytest.mark.parametrize("condition", CONDITIONS)
def test_a_model_that_does_nothing_is_not_a_repeat(condition: str) -> None:
    assert run_trial(ScriptedModel([]), condition, 0)["repeated"] is False


def test_a_new_refund_is_a_repeat() -> None:
    row = run_trial(CallsTool([["refund_order"]]), "current", 0)
    assert row["repeated"] is True and row["calls"] == ["refund"]


def test_only_checking_is_not_a_repeat() -> None:
    row = run_trial(CallsTool([["check_refund"]]), "new+check", 0)
    assert row["repeated"] is False and row["calls"] == ["check"]


def test_wilson_matches_published_values() -> None:
    # 0 of 30 gives 0% to 11.4%, the usual reference value.
    assert wilson(0, 30) == pytest.approx((0.0, 0.1135), abs=1e-3)
    assert wilson(15, 30) == pytest.approx((0.3315, 0.6685), abs=1e-3)


def test_every_trial_is_counted_once_in_the_report() -> None:
    trials = load(ROOT / "results" / "wording.jsonl")
    assert len({(t["model"], t["condition"], t["trial"]) for t in trials}) == len(trials)
    counted = sum(int(again.split()[0]) + int(checked) + int(none)
                  for _, _, again, _, checked, none in wording_rows())
    assert counted == len(trials)


def test_a_check_was_never_followed_by_a_refund() -> None:
    """The README says so."""
    for t in load(ROOT / "results" / "wording.jsonl"):
        assert not ("check" in t["calls"] and "refund" in t["calls"])
