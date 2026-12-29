"""Run cases and save the results.

python -m crashlab                                              every scenario
python -m crashlab three_steps                                  one scenario
python -m crashlab three_steps crewai-default c:after SIGKILL   one case
Add --safe to any of these to switch on the safe action helper.
Add --logs to save what each process printed, and the ledger's truth, in logs/.
"""

import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from crashlab.cases import STEPS, grid
from crashlab.runner import run_case, run_cases

RESULTS = Path(__file__).parent.parent / "results"
LOGS = Path(__file__).parent.parent / "logs"


def show(case: dict[str, Any]) -> None:
    counts = " ".join(f"{step}={n}" for step, n in case["counts"].items())
    bad = {step: v for step, v in case["verdicts"].items() if v != "once"}
    print(f"{case['setup']:24} {case['signal']:8} {case['crash_at']:17} {counts}  {bad or 'ok'}"
          + ("  HUNG" if case["hung"] else ""))


def save(name: str, cases: list[dict[str, Any]]) -> None:
    """Every results file carries the exact versions that produced it."""
    # Imported here because loading both frameworks takes several seconds.
    from crashlab.adapters import crewai_adapter, strands_adapter

    data = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()}",
        "versions": crewai_adapter.versions() | strands_adapter.versions(),
        "cases": cases,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", "utf-8")
    print(f"saved {name}: {len(cases)} cases, {data['versions']}")


def main(args: list[str]) -> None:
    safe = "--safe" in args
    log_dir = LOGS if "--logs" in args else None
    args = [arg for arg in args if arg not in ("--safe", "--logs")]
    if len(args) == 4:
        scenario, setup, crash_at, signal_name = args
        show(run_case(setup, scenario, crash_at, signal_name, safe, log_dir))
        return
    for scenario in args or STEPS:
        cases = run_cases(grid(scenario, safe), safe, log_dir)
        for case in cases:
            show(case)
        save(f"{scenario}_safe" if safe else scenario, cases)


if __name__ == "__main__":
    main(sys.argv[1:])
