"""One real action, and the code that kills the process around it.

The kill point is a string such as "c:after", passed in the CRASH_AT variable:
  before - the action has not happened yet
  after  - the action happened, the framework has not saved that yet
  saved  - the framework has saved the step (the adapter calls crash_if)
"""

import os
import signal
import time
from dataclasses import dataclass

from crashlab.ledger import Ledger

KILL_POINTS = ("before", "after", "saved")


@dataclass(frozen=True)
class Context:
    """Everything a child process needs to know, read from its environment."""

    run_id: str
    attempt: int
    ledger_path: str
    state_dir: str
    crash_at: str
    signal_name: str

    @classmethod
    def from_env(cls) -> "Context":
        return cls(
            run_id=os.environ["RUN_ID"],
            attempt=int(os.environ["ATTEMPT"]),
            ledger_path=os.environ["LEDGER"],
            state_dir=os.environ["STATE_DIR"],
            crash_at=os.environ.get("CRASH_AT", ""),
            signal_name=os.environ.get("CRASH_SIGNAL", "SIGKILL"),
        )


def crash_if(ctx: Context, step: str, point: str) -> None:
    """Send this process the chosen signal if this is the chosen kill point."""
    if ctx.crash_at != f"{step}:{point}":
        return
    os.kill(os.getpid(), getattr(signal, ctx.signal_name))
    # SIGKILL never gets here. A SIGTERM handler runs on the main thread while
    # this one may be a worker, so wait here instead of carrying on with the step.
    time.sleep(5)


def act(ctx: Context, step: str) -> str:
    """The side effect. In real life: send the email, charge the card."""
    crash_if(ctx, step, "before")
    ledger = Ledger(ctx.ledger_path)
    ledger.record_action(ctx.run_id, step, ctx.attempt)
    ledger.close()
    crash_if(ctx, step, "after")
    return f"{step} done"
