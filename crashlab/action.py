"""One real action, and the code that kills the process around it.

The kill point is a string such as "c:after", passed in the CRASH_AT variable:
  before - the action has not happened yet
  after  - the action happened, the framework has not saved that yet
  saved  - the framework has saved the step (the adapter calls crash_if)
With the safe action helper there is one more:
  gap    - the action happened, the helper has not saved its key yet
"""

import os
import signal
import time
from dataclasses import dataclass

from crashlab.ledger import Ledger
from crashlab.safe_action import run_once

KILL_POINTS = ("before", "after", "saved")

# In parallel scenarios the "slow" step waits first, so the order never changes:
# "fast" has been done and saved by the time "slow" acts.
DELAY_SECONDS = {"slow": 2.0}


@dataclass(frozen=True)
class Context:
    """Everything a child process needs to know, read from its environment."""

    run_id: str
    attempt: int
    ledger_path: str
    state_dir: str
    crash_at: str
    signal_name: str
    safe: bool = False  # use the safe action helper
    log: bool = False  # have the framework report what it does on stdout

    @classmethod
    def from_env(cls) -> "Context":
        return cls(
            run_id=os.environ["RUN_ID"],
            attempt=int(os.environ["ATTEMPT"]),
            ledger_path=os.environ["LEDGER"],
            state_dir=os.environ["STATE_DIR"],
            crash_at=os.environ.get("CRASH_AT", ""),
            signal_name=os.environ.get("CRASH_SIGNAL", "SIGKILL"),
            safe=os.environ.get("SAFE") == "1",
            log=os.environ.get("LOG") == "1",
        )


def crash_if(ctx: Context, step: str, point: str) -> None:
    """Send this process the chosen signal if this is the chosen kill point."""
    if ctx.crash_at != f"{step}:{point}":
        return
    os.kill(os.getpid(), getattr(signal, ctx.signal_name))
    # SIGKILL never gets here. A SIGTERM handler runs on the main thread, while
    # this may be a worker thread. Python cannot stop a worker, so after giving
    # the handler time to run, this step carries on, as it would in real life.
    time.sleep(2)


def act(ctx: Context, step: str) -> str:
    """The side effect. In real life: send the email, charge the card."""
    time.sleep(DELAY_SECONDS.get(step, 0))
    crash_if(ctx, step, "before")
    ledger = Ledger(ctx.ledger_path)

    def outside_action() -> str:
        ledger.record_action(ctx.run_id, step, ctx.attempt)
        crash_if(ctx, step, "gap")
        return f"{step} done"

    if ctx.safe:
        result = run_once(ledger, f"{ctx.run_id}:{step}", outside_action)
    else:
        result = outside_action()
    ledger.close()
    crash_if(ctx, step, "after")
    return result
