"""The ledger must keep a row even when the process dies right after writing it."""

import os
import signal
import subprocess
import sys
from pathlib import Path

from crashlab.ledger import Ledger
from crashlab.verdict import verdicts

WRITE_THEN_DIE = """
import os, signal, sys
from crashlab.ledger import Ledger
Ledger(sys.argv[1]).record_action("r", "a", 0)
os.kill(os.getpid(), signal.SIGKILL)
"""


def test_row_survives_sigkill(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    child = subprocess.run([sys.executable, "-c", WRITE_THEN_DIE, str(path)])
    assert child.returncode == -signal.SIGKILL
    ledger = Ledger(path)
    assert ledger.counts("r") == {"a": 1}
    row = ledger.db.execute("SELECT step, attempt, pid FROM actions").fetchone()
    assert row[:2] == ("a", 0) and row[2] != os.getpid()


def test_ledger_uses_wal(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.db")
    assert ledger.db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_verdicts(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.db")
    for step in ("a", "b", "b"):
        ledger.record_action("r", step, 0)
    ledger.record_exit("r", 0, -9)
    ledger.record_exit("r", 1, 0)
    steps = ["a", "b", "c"]
    assert verdicts(ledger, "r", steps, documented=set()) == {
        "a": "once", "b": "repeated", "c": "lost"}
    assert verdicts(ledger, "r", steps, documented={"b"})["b"] == "documented"
    ledger.record_exit("r", 2, 1)
    assert verdicts(ledger, "r", steps, documented=set())["c"] == "resume_failed"
