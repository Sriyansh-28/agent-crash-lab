"""CrewAI: run a Flow with checkpoints, and resume it from the newest one."""

from importlib.metadata import version
from pathlib import Path
from typing import Any

from crewai import Flow
from crewai.events import crewai_event_bus
from crewai.events.types.checkpoint_events import CheckpointCompletedEvent
from crewai.flow.flow import listen, start
from crewai.state.checkpoint_config import CheckpointConfig

from crashlab.action import Context, act, crash_if

# Which events make CrewAI write a checkpoint, for each setup we test.
ON_EVENTS: dict[str, dict[str, Any]] = {
    "crewai-default": {},
    "crewai-all-events": {"on_events": ["*"]},
}


def versions() -> dict[str, str]:
    return {"crewai": version("crewai")}


def run(ctx: Context, setup: str, scenario: str) -> None:
    config = CheckpointConfig(location=ctx.state_dir, **ON_EVENTS[setup])
    _crash_after_save(ctx)
    SCENARIOS[scenario](ctx)(checkpoint=config).kickoff()


def resume(ctx: Context, setup: str, scenario: str) -> None:
    newest = newest_checkpoint(ctx.state_dir)
    if newest is None:
        # Killed before the first save: there is nothing to resume from, so a
        # user has no choice but to start again.
        run(ctx, setup, scenario)
        return
    config = CheckpointConfig(
        location=ctx.state_dir, restore_from=newest, **ON_EVENTS[setup]
    )
    _crash_after_save(ctx)
    SCENARIOS[scenario](ctx).from_checkpoint(config).kickoff()


def newest_checkpoint(state_dir: str) -> Path | None:
    files = Path(state_dir).rglob("*.json")
    return max(files, key=lambda f: (f.stat().st_mtime_ns, f.name), default=None)


def _crash_after_save(ctx: Context) -> None:
    """Crash as soon as a finished checkpoint contains the chosen step."""

    def handler(source: Any, event: CheckpointCompletedEvent, state: Any) -> None:
        for entity in state.root:
            for step in getattr(entity, "_completed_methods", ()):
                crash_if(ctx, str(step), "saved")

    # Private call, used on purpose: the public one runs handlers on another
    # thread, so the flow could start the next step before the kill lands.
    crewai_event_bus._register_inline_handler(CheckpointCompletedEvent, handler)


def _three_steps(ctx: Context) -> type[Flow]:
    class ThreeSteps(Flow):
        @start()
        def a(self) -> str:
            return act(ctx, "a")

        @listen(a)
        def b(self) -> str:
            return act(ctx, "b")

        @listen(b)
        def c(self) -> str:
            return act(ctx, "c")

    return ThreeSteps


SCENARIOS = {"three_steps": _three_steps}
