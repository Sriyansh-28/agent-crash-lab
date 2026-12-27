"""Turn ledger rows into one word per step. Nothing here asks the framework."""

from crashlab.ledger import Ledger


def verdicts(ledger: Ledger, run_id: str, steps: list[str], documented: set[str]) -> dict[str, str]:
    """documented: steps that the framework's docs say may run again after a resume."""
    counts = ledger.counts(run_id)
    resume_failed = ledger.last_exit_code(run_id) != 0
    return {
        step: _verdict(counts.get(step, 0), resume_failed, step in documented) for step in steps
    }


def _verdict(count: int, resume_failed: bool, documented: bool) -> str:
    if count > 1:
        return "documented" if documented else "repeated"
    if count == 1:
        return "once"
    return "resume_failed" if resume_failed else "lost"
