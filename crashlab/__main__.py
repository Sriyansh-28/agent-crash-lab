"""python -m crashlab: run the cases, save them, and print the table."""

import json
import platform
from datetime import datetime, timezone
from pathlib import Path

from crashlab.adapters import crewai_adapter, strands_adapter
from crashlab.runner import run_cases

RESULTS = Path(__file__).parent.parent / "results"
SETUPS = ["crewai-default", "crewai-all-events", "strands-file"]

# Counts from the test on 27 December 2026, which this must reproduce.
KNOWN = {
    "crewai-default": {"a": 1, "b": 1, "c": 2},
    "crewai-all-events": {"a": 2, "b": 2, "c": 2},
    "strands-file": {"a": 1, "b": 1, "c": 2},
}


def save(name: str, cases: list[dict]) -> None:
    """Every results file carries the exact versions that produced it."""
    data = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()}",
        "versions": crewai_adapter.versions() | strands_adapter.versions(),
        "cases": cases,
    }
    print(name, data["versions"], "python", data["python"])
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", "utf-8")


def main() -> None:
    cases = run_cases([(setup, "three_steps", "c:after") for setup in SETUPS])
    save("scenario1_known", cases)
    for case in cases:
        known = KNOWN[case["setup"]]
        print(case["setup"], "got", case["counts"], "known", known,
              "MATCH" if case["counts"] == known else "DIFFERENT", case["exit_codes"])


if __name__ == "__main__":
    main()
