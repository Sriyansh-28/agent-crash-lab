"""The process that gets killed. Attempt 0 runs the scenario, later ones resume it."""

import importlib
import sys

from crashlab.action import Context


def main() -> None:
    setup, scenario = sys.argv[1:]
    framework = setup.split("-")[0]
    adapter = importlib.import_module(f"crashlab.adapters.{framework}_adapter")
    ctx = Context.from_env()
    if ctx.log:
        adapter.start_log()
    step = adapter.run if ctx.attempt == 0 else adapter.resume
    step(ctx, setup, scenario)


if __name__ == "__main__":
    main()
