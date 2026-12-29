"""Start a child process, let it be killed, resume it, and read the ledger."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import IO, Any

from crashlab.cases import STEPS, Case, documented_steps
from crashlab.ledger import Ledger
from crashlab.verdict import verdicts

# A child that is still alive after this long is stuck. It gets SIGKILL, as
# Kubernetes does 30 seconds after a SIGTERM that did not work.
HANG_SECONDS = 30
WORKERS = 4  # cases at once; each child needs a few hundred MB of memory


def run_cases(
    cases: list[Case], safe: bool = False, log_dir: Path | None = None
) -> list[dict[str, Any]]:
    """Run independent cases side by side. Each has its own folder and ledger."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda case: run_case(*case, safe, log_dir), cases))


def run_case(
    setup: str, scenario: str, crash_at: str, signal_name: str, safe: bool = False,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Run one scenario, kill it at crash_at, then resume it.

    "b:after+c:before" kills the first process at b and the resumed one at c.
    log_dir: save what each process printed to log_dir/<run id>/attempt-0.log,
    attempt-1.log and so on, with the framework's own reporting switched on. The
    truth from the ledger goes next to them in case.json, never into a log.
    """
    run_id = uuid.uuid4().hex[:12]
    steps = STEPS[scenario]
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger(Path(folder) / "ledger.db")
        exit_codes, hung = [], False
        for attempt, point in enumerate([*crash_at.split("+"), ""]):
            crash = {"CRASH_AT": point, "CRASH_SIGNAL": signal_name, "SAFE": "1" if safe else ""}
            child, stuck = _child(
                folder, ledger, run_id, attempt, setup, scenario, crash,
                log_dir and log_dir / run_id,
            )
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
        if log_dir:
            rows = ledger.db.execute("SELECT step, attempt FROM actions ORDER BY id").fetchall()
            truth = json.dumps(result | {"actions": rows}, indent=2)
            (log_dir / run_id / "case.json").write_text(truth + "\n", "utf-8")
        ledger.close()
    return result


def _child(
    folder: str, ledger: Ledger, run_id: str, attempt: int,
    setup: str, scenario: str, crash: dict[str, str], log_dir: Path | None = None,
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
        "CREWAI_DISABLE_VERSION_CHECK": "true",
        "OTEL_SDK_DISABLED": "true",
        # The same for LangGraph, which can send traces to LangSmith.
        "LANGSMITH_TRACING": "false",
    }
    command = [sys.executable, "-m", "crashlab.child", setup, scenario]
    if log_dir is None:
        return _wait(command, env, ledger, run_id, attempt, subprocess.DEVNULL, subprocess.PIPE)
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"attempt-{attempt}.log"
    # The child writes straight to the file, without a buffer, so a kill cuts the
    # log off where it would in real life.
    env |= {"LOG": "1", "PYTHONUNBUFFERED": "1"}
    with path.open("w") as log:
        child, stuck = _wait(command, env, ledger, run_id, attempt, log, subprocess.STDOUT)
    child.stderr = path.read_text("utf-8", errors="replace")
    return child, stuck


def _wait(
    command: list[str], env: dict[str, str], ledger: Ledger, run_id: str, attempt: int,
    stdout: int | IO[str], stderr: int,
) -> tuple[subprocess.CompletedProcess[str], bool]:
    child = subprocess.Popen(command, env=env, text=True, stdout=stdout, stderr=stderr)
    stuck = False
    try:
        _, errors = child.communicate(timeout=HANG_SECONDS)
    except subprocess.TimeoutExpired:
        stuck = True
        child.kill()
        _, errors = child.communicate()
    ledger.record_exit(run_id, attempt, child.returncode)
    return subprocess.CompletedProcess(command, child.returncode, stderr=errors), stuck
