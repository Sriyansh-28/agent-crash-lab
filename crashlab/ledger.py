"""The ledger: an SQLite file that records what really happened.

Actions write to it themselves. The frameworks under test never touch it, so it
stays correct even when a framework's own saved state is wrong.
"""

import os
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS actions (
    id      INTEGER PRIMARY KEY,
    run_id  TEXT    NOT NULL,
    step    TEXT    NOT NULL,
    attempt INTEGER NOT NULL,  -- 0 = first process, 1 = first resume, ...
    pid     INTEGER NOT NULL,
    time    REAL    NOT NULL
);
CREATE TABLE IF NOT EXISTS processes (
    run_id    TEXT    NOT NULL,
    attempt   INTEGER NOT NULL,
    exit_code INTEGER NOT NULL,  -- negative = killed by that signal number
    PRIMARY KEY (run_id, attempt)
);
CREATE TABLE IF NOT EXISTS results (  -- used only by safe_action.py
    key    TEXT PRIMARY KEY,
    result TEXT NOT NULL
);
"""


class Ledger:
    def __init__(self, path: str | Path) -> None:
        # isolation_level=None means autocommit: every INSERT is durable on its own.
        self.db = sqlite3.connect(path, timeout=30, isolation_level=None)
        # WAL lets the parent read while a child writes, and a committed row
        # survives SIGKILL because it is already in the -wal file.
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def record_action(self, run_id: str, step: str, attempt: int) -> None:
        """Called by the action itself, at the moment it takes effect."""
        self.db.execute(
            "INSERT INTO actions (run_id, step, attempt, pid, time) VALUES (?, ?, ?, ?, ?)",
            (run_id, step, attempt, os.getpid(), time.time()),
        )

    def record_exit(self, run_id: str, attempt: int, exit_code: int) -> None:
        """Called by the parent when a child process ends."""
        self.db.execute(
            "INSERT INTO processes (run_id, attempt, exit_code) VALUES (?, ?, ?)",
            (run_id, attempt, exit_code),
        )

    def counts(self, run_id: str) -> dict[str, int]:
        """How many times each step really happened."""
        rows = self.db.execute(
            "SELECT step, COUNT(*) FROM actions WHERE run_id = ? GROUP BY step", (run_id,)
        )
        return dict(rows.fetchall())

    def saved_result(self, key: str) -> str | None:
        row = self.db.execute("SELECT result FROM results WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def save_result(self, key: str, result: str) -> None:
        self.db.execute("INSERT INTO results (key, result) VALUES (?, ?)", (key, result))

    def last_exit_code(self, run_id: str) -> int | None:
        row = self.db.execute(
            "SELECT exit_code FROM processes WHERE run_id = ? ORDER BY attempt DESC LIMIT 1",
            (run_id,),
        ).fetchone()
        return row[0] if row else None

    def close(self) -> None:
        self.db.close()
