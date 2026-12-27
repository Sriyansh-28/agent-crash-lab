"""What we test: the setups, the scenarios, and every way to kill them."""

from itertools import product

from crashlab.action import KILL_POINTS

# scenario -> its steps, in order
STEPS = {
    "three_steps": ["a", "b", "c"],
    "parallel": ["a", "fast", "slow", "join"],
    "crew_tools": ["a", "b", "c"],
    "two_tools": ["fast", "slow"],
    "approval": ["draft", "ask", "send"],
    "killed_twice": ["a", "b", "c"],
    "storage": ["a", "b", "c"],
}

# scenario -> the setups that can run it
SETUPS = {
    "three_steps": [
        "crewai-default",
        "crewai-all-events",
        "crewai-sigterm",
        "strands-file",
        "strands-snapshot",
    ],
    "parallel": ["crewai-default", "crewai-all-events", "strands-file", "strands-snapshot"],
    "crew_tools": ["crewai-default", "crewai-all-events"],
    "two_tools": ["strands-file", "strands-snapshot"],
    "approval": ["crewai-default", "crewai-all-events", "strands-file", "strands-snapshot"],
    "killed_twice": ["crewai-default", "crewai-all-events", "strands-file", "strands-snapshot"],
    "storage": [
        "crewai-default",
        "crewai-default-sqlite",
        "crewai-all-events",
        "crewai-all-events-sqlite",
    ],
}

# These two only use SIGKILL, to keep the full run short.
SIGNALS = {"killed_twice": ["SIGKILL"], "storage": ["SIGKILL"]}
BOTH_SIGNALS = ["SIGKILL", "SIGTERM"]

# (framework, scenario, step) -> where the docs say this step may run again after
# a resume. Such a repeat is "documented", not "repeated".
DOCUMENTED = {
    ("strands", "approval", "ask"): (
        "https://strandsagents.com/docs/user-guide/sdk/interrupts/ "
        "(a tool that raises an interrupt runs again when the agent resumes)"
    ),
}

Case = tuple[str, str, str, str]  # setup, scenario, crash_at, signal


def grid(scenario: str, safe: bool = False) -> list[Case]:
    """safe: the safe action helper is on, which adds the "gap" kill point."""
    points = (*KILL_POINTS, "gap") if safe else KILL_POINTS
    return [
        (setup, scenario, crash_at, signal_name)
        for setup in SETUPS[scenario]
        for signal_name in SIGNALS.get(scenario, BOTH_SIGNALS)
        for crash_at in _crashes(scenario, points)
    ]


def _crashes(scenario: str, points: tuple[str, ...]) -> list[str]:
    if scenario == "killed_twice":
        # First kill around b, second kill around c while resuming. The extra
        # case kills the resume at the same place as the first run.
        pairs = product(KILL_POINTS, KILL_POINTS)
        return ["b:after+b:after"] + [f"b:{first}+c:{second}" for first, second in pairs]
    return [f"{step}:{point}" for step in STEPS[scenario] for point in points]


def documented_steps(setup: str, scenario: str) -> set[str]:
    framework = setup.split("-")[0]
    return {step for step in STEPS[scenario] if (framework, scenario, step) in DOCUMENTED}
