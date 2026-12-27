"""Start a child process, let it be killed, resume it, and read the ledger."""

import os
import signal
import subprocess
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from crashlab.ledger import Ledger

STEPS = {"three_steps": ["a", "b", "c"]}
TIMEOUT_SECONDS = 120
WORKERS = 3  # cases at once; each child needs a few hundred MB of memory


def run_cases(cases: list[tuple[str, ...]]) -> list[dict[str, Any]]:
    """Run independent cases side by side. Each has its own folder and ledger."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda case: run_case(*case), cases))


def run_case(
    setup: str, scenario: str, crash_at: str = "", signal_name: str = "SIGKILL"
) -> dict[str, Any]:
    """Run one scenario with one kill, then resume it once."""
    run_id = uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        ledger = Ledger(Path(folder) / "ledger.db")
        first, _ = _child(folder, ledger, run_id, 0, setup, scenario, crash_at, signal_name)
        exit_codes, errors = [first], ""
        if crash_at:
            code, errors = _child(folder, ledger, run_id, 1, setup, scenario, "", signal_name)
            exit_codes.append(code)
        counts = ledger.counts(run_id)
        ledger.close()
    return {
        "setup": setup,
        "scenario": scenario,
        "crash_at": crash_at,
        "signal": signal_name if crash_at else "",
        "counts": {step: counts.get(step, 0) for step in STEPS[scenario]},
        "exit_codes": exit_codes,
        "resume_error": errors[-500:] if exit_codes[-1] != 0 else "",
    }


def _child(
    folder: str, ledger: Ledger, run_id: str, attempt: int,
    setup: str, scenario: str, crash_at: str, signal_name: str,
) -> tuple[int, str]:
    env = os.environ | {
        "RUN_ID": run_id,
        "ATTEMPT": str(attempt),
        "LEDGER": str(Path(folder) / "ledger.db"),
        "STATE_DIR": str(Path(folder) / "state"),
        "CRASH_AT": crash_at,
        "CRASH_SIGNAL": signal_name,
        # Keep CrewAI from sending telemetry or traces over the network.
        "CREWAI_DISABLE_TELEMETRY": "true",
        "CREWAI_TRACING_ENABLED": "false",
        "OTEL_SDK_DISABLED": "true",
    }
    done = subprocess.run(
        [sys.executable, "-m", "crashlab.child", setup, scenario],
        env=env, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
    )
    ledger.record_exit(run_id, attempt, done.returncode)
    if crash_at and signal_name == "SIGKILL" and done.returncode != -signal.SIGKILL:
        raise RuntimeError(f"{setup} was not killed at {crash_at}:\n{done.stderr[-2000:]}")
    return done.returncode, done.stderr
