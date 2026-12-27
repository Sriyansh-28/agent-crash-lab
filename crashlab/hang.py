"""How often CrewAI gets stuck on SIGTERM. python -m crashlab.hang

The signal is sent by a worker thread that has only just started, while the main
thread may still hold the lock it needs to start workers. That is the worst
moment, chosen on purpose, so this is not how often it happens in normal use.
"""

from crashlab.__main__ import save
from crashlab.runner import run_cases

SETUPS = ["crewai-default", "crewai-sigterm", "crewai-all-events"]
REPEATS = 20


def main() -> None:
    for_each = [(setup, "three_steps", "a:before", "SIGTERM") for setup in SETUPS]
    cases = run_cases(for_each * REPEATS)
    for setup in SETUPS:
        hung = sum(case["hung"] for case in cases if case["setup"] == setup)
        print(f"{setup}: stuck in {hung} of {REPEATS}")
    save("sigterm_hang", cases)


if __name__ == "__main__":
    main()
