"""CrewAI: run a Flow or Crew with checkpoints, and resume from the newest one."""

import sqlite3
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

from crewai import Agent, Crew, Flow, Task
from crewai.events import crewai_event_bus
from crewai.events.stream_context import add_stream_sink
from crewai.events.types.checkpoint_events import CheckpointCompletedEvent
from crewai.flow import HumanFeedbackPending, human_feedback
from crewai.flow.flow import and_, listen, start
from crewai.flow.persistence import SQLiteFlowPersistence
from crewai.llms.base_llm import BaseLLM
from crewai.state.checkpoint_config import CheckpointConfig
from crewai.state.provider.sqlite_provider import SqliteProvider
from crewai.tools import tool

from crashlab.action import Context, act, crash_if

# Which events make CrewAI write a checkpoint, for each setup we test.
ON_EVENTS: dict[str, dict[str, Any]] = {
    "crewai-default": {},
    "crewai-all-events": {"on_events": ["*"]},
    "crewai-sigterm": {"on_events": ["method_execution_finished", "SIGTERM"]},
}


def versions() -> dict[str, str]:
    return {"crewai": version("crewai")}


def start_log() -> None:
    """Print every CrewAI event as JSON, in order, next to CrewAI's console output."""

    def write(source: Any, event: Any) -> None:
        sys.stdout.write(event.model_dump_json(exclude_none=True, fallback=str) + "\n")

    add_stream_sink(write)


def _config(ctx: Context, setup: str, **extra: Any) -> CheckpointConfig:
    events = ON_EVENTS[setup.removesuffix("-sqlite")]
    if setup.endswith("sqlite"):
        location = f"{ctx.state_dir}/checkpoints.db"
        return CheckpointConfig(location=location, provider=SqliteProvider(), **events, **extra)
    return CheckpointConfig(location=ctx.state_dir, **events, **extra)


def run(ctx: Context, setup: str, scenario: str) -> None:
    config = _config(ctx, setup)
    _crash_after_save(ctx)
    if scenario == "crew_tools":
        _crew(config).kickoff()
    elif scenario == "approval":
        flow = _approval(ctx)(checkpoint=config, persistence=_pending_store(ctx))
        _finish_approval(ctx, config, flow.kickoff(inputs={"id": ctx.run_id}))
    else:
        FLOWS[scenario](ctx)(checkpoint=config).kickoff()


def resume(ctx: Context, setup: str, scenario: str) -> None:
    if scenario == "approval" and _pending_store(ctx).load_pending_feedback(ctx.run_id):
        # Paused flows have their own way to resume, which does not use checkpoints.
        _crash_after_save(ctx)
        _approve(ctx, _config(ctx, setup), ctx.run_id)
        return
    newest = newest_checkpoint(ctx.state_dir, setup)
    if newest is None:
        # Killed before the first save: there is nothing to resume from, so a
        # user has no choice but to start again.
        run(ctx, setup, scenario)
        return
    config = _config(ctx, setup, restore_from=newest)
    _crash_after_save(ctx)
    if scenario == "crew_tools":
        crew = Crew.from_checkpoint(config)
        # The docs say a custom model is not restored and must be set again.
        for agent in crew.agents:
            agent.llm = ScriptedLLM(model="scripted")
        crew.kickoff()
    elif scenario == "approval":
        flow = _approval(ctx).from_checkpoint(config)
        flow.persistence = _pending_store(ctx)
        _finish_approval(ctx, _config(ctx, setup), flow.kickoff())
    else:
        FLOWS[scenario](ctx).from_checkpoint(config).kickoff()


def newest_checkpoint(state_dir: str, setup: str) -> Path | str | None:
    if setup.endswith("sqlite"):
        path = Path(state_dir) / "checkpoints.db"
        if not path.exists():
            return None
        newest = "SELECT id FROM checkpoints ORDER BY rowid DESC LIMIT 1"
        row = sqlite3.connect(path).execute(newest).fetchone()
        return f"{path}#{row[0]}" if row else None
    files = Path(state_dir).rglob("*.json")
    return max(files, key=lambda f: (f.stat().st_mtime_ns, f.name), default=None)


def _crash_after_save(ctx: Context) -> None:
    """Crash as soon as a finished checkpoint contains the chosen step."""

    def handler(source: Any, event: CheckpointCompletedEvent, state: Any) -> None:
        for entity in state.root:
            for step in _finished_steps(entity):
                crash_if(ctx, step, "saved")

    # Private call, used on purpose: the public one runs handlers on another
    # thread, so the flow could start the next step before the kill lands.
    crewai_event_bus._register_inline_handler(CheckpointCompletedEvent, handler)


def _finished_steps(entity: Any) -> list[str]:
    if isinstance(entity, Crew):
        return [task.name or "" for task in entity.tasks if task.output is not None]
    return [str(method) for method in getattr(entity, "_completed_methods", ())]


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


def _parallel(ctx: Context) -> type[Flow]:
    class Parallel(Flow):
        @start()
        def a(self) -> str:
            return act(ctx, "a")

        @listen(a)
        def fast(self) -> str:
            return act(ctx, "fast")

        @listen(a)
        def slow(self) -> str:
            return act(ctx, "slow")

        @listen(and_(fast, slow))
        def join(self) -> str:
            return act(ctx, "join")

    return Parallel


FLOWS = {
    "three_steps": _three_steps,
    "parallel": _parallel,
    "killed_twice": _three_steps,
    "storage": _three_steps,
}


class PauseForPerson:
    """Stops the flow until a person answers, possibly days later."""

    def request_feedback(self, context: Any, flow: Flow) -> str:
        raise HumanFeedbackPending(context=context)


def _approval(ctx: Context) -> type[Flow]:
    class Approval(Flow):
        @start()
        def draft(self) -> str:
            return act(ctx, "draft")

        @listen(draft)
        @human_feedback(message="Send it?", provider=PauseForPerson())
        def ask(self) -> str:
            return act(ctx, "ask")

        @listen(ask)
        def send(self) -> str:
            return act(ctx, "send")

    return Approval


def _pending_store(ctx: Context) -> SQLiteFlowPersistence:
    Path(ctx.state_dir).mkdir(parents=True, exist_ok=True)
    return SQLiteFlowPersistence(f"{ctx.state_dir}/pending.db")


def _finish_approval(ctx: Context, config: CheckpointConfig, result: Any) -> None:
    """If the flow paused, wait for the person. They always say yes."""
    if isinstance(result, HumanFeedbackPending):
        crash_if(ctx, "ask", "saved")  # killed while waiting
        # A flow restored from a checkpoint can have a new id, so use the one it gives.
        _approve(ctx, config, result.context.flow_id)


def _approve(ctx: Context, config: CheckpointConfig, flow_id: str) -> None:
    store = _pending_store(ctx)
    _approval(ctx).from_pending(flow_id, store, checkpoint=config).resume("yes")


# A checkpoint stores a tool as the import path of its function, so these have to
# be top-level functions that read the context for themselves.
@tool("tool_a")
def tool_a() -> str:
    """Do step a."""
    return act(Context.from_env(), "a")


@tool("tool_b")
def tool_b() -> str:
    """Do step b."""
    return act(Context.from_env(), "b")


@tool("tool_c")
def tool_c() -> str:
    """Do step c."""
    return act(Context.from_env(), "c")


class ScriptedLLM(BaseLLM):
    """Calls the task's tool once, then answers. No network, no cost."""

    def call(self, messages: Any, *args: Any, **kwargs: Any) -> str:
        text = messages if isinstance(messages, str) else str(messages)
        step = text.split("Use the tool tool_")[-1][0]
        if f"{step} done" in text:
            return f"Thought: I now know the final answer\nFinal Answer: {step} done"
        return f"Thought: I need the tool\nAction: tool_{step}\nAction Input: {{}}"


def _crew(config: CheckpointConfig) -> Crew:
    tools = {"a": tool_a, "b": tool_b, "c": tool_c}
    agents = {
        step: Agent(
            role=f"worker {step}", goal="Finish the task", backstory="A careful worker",
            tools=[tools[step]], llm=ScriptedLLM(model="scripted"),
        )
        for step in tools
    }
    tasks = [
        Task(
            name=step, description=f"Use the tool tool_{step} once.",
            expected_output="A short confirmation", agent=agents[step],
        )
        for step in tools
    ]
    return Crew(agents=list(agents.values()), tasks=tasks, checkpoint=config)
