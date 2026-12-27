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

from crashlab.cases import STEPS, Case, documented_steps
from crashlab.ledger import Ledger
from crashlab.verdict import verdicts

# A child that is still alive after this long is stuck. It gets SIGKILL, as
# Kubernetes does 30 seconds after a SIGTERM that did not work.
HANG_SECONDS = 30
WORKERS = 4  # cases at once; each child needs a few hundred MB of memory


def run_cases(cases: list[Case], safe: bool = False) -> list[dict[str, Any]]:
    """Run independent cases side by side. Each has its own folder and ledger."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda case: run_case(*case, safe), cases))


def run_case(
    setup: str, scenario: str, crash_at: str, signal_name: str, safe: bool = False
) -> dict[str, Any]:
    """Run one scenario, kill it at crash_at, then resume it.

    "b:after+c:before" kills the first process at b and the resumed one at c.
    """
    run_id = uuid.uuid4().hex[:12]
    steps = STEPS[scenario]
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger(Path(folder) / "ledger.db")
        exit_codes, hung = [], False
        for attempt, point in enumerate([*crash_at.split("+"), ""]):
            crash = {"CRASH_AT": point, "CRASH_SIGNAL": signal_name, "SAFE": "1" if safe else ""}
            child, stuck = _child(folder, ledger, run_id, attempt, setup, scenario, crash)
            exit_codes.append(child.returncode)
            hung = hung or stuck
            if point and signal_name == "SIGKILL" and child.returncode != -signal.SIGKILL:
                raise RuntimeError(f"{setup} was not killed at {point}:\n{child.stderr[-2000:]}")
        counts = ledger.counts(run_id)
        result = {
            "setup": setup,
            "scenario": scenario,
            "crash_at": crash_at,
            "signal": signal_name,
            "safe": safe,
            "counts": {step: counts.get(step, 0) for step in steps},
            "verdicts": verdicts(ledger, run_id, steps, documented_steps(setup, scenario)),
            "exit_codes": exit_codes,
            "hung": hung,
            "resume_error": child.stderr[-500:] if child.returncode else "",
        }
        ledger.close()
    return result


def _child(
    folder: str, ledger: Ledger, run_id: str, attempt: int,
    setup: str, scenario: str, crash: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], bool]:
    """Run one child process. The bool says whether it got stuck."""
    env = os.environ | crash | {
        "RUN_ID": run_id,
        "ATTEMPT": str(attempt),
        "LEDGER": str(Path(folder) / "ledger.db"),
        "STATE_DIR": str(Path(folder) / "state"),
        # Keep CrewAI from sending telemetry or traces over the network.
        "CREWAI_DISABLE_TELEMETRY": "true",
        "CREWAI_TRACING_ENABLED": "false",
        "OTEL_SDK_DISABLED": "true",
    }
    command = [sys.executable, "-m", "crashlab.child", setup, scenario]
    child = subprocess.Popen(
        command, env=env, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    stuck = False
    try:
        _, errors = child.communicate(timeout=HANG_SECONDS)
    except subprocess.TimeoutExpired:
        stuck = True
        child.kill()
        _, errors = child.communicate()
    ledger.record_exit(run_id, attempt, child.returncode)
    return subprocess.CompletedProcess(command, child.returncode, stderr=errors), stuck
