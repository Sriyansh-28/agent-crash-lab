"""Strands: run an agent or graph, and resume it with its own session manager."""

import dataclasses
import json
import logging
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

from strands import Agent, ToolContext, tool
from strands.hooks import AfterNodeCallEvent, HookRegistry, MessageAddedEvent, events
from strands.hooks.registry import HookOrder
from strands.multiagent import GraphBuilder
from strands.multiagent.graph import Graph, GraphState
from strands.session import SessionManager, SnapshotSessionManager
from strands.session.file_session_manager import FileSessionManager
from strands.storage import LocalFileStorage

from crashlab.action import Context, act, crash_if
from crashlab.scripted_model import ScriptedModel, finished_steps

# Each scenario is the scripted model's plan: a list of turns, each a list of tools.
PLANS = {
    "three_steps": [["a"], ["b"], ["c"]],
    "two_tools": [["fast", "slow"]],
    "approval": [["draft"], ["send"]],
    "killed_twice": [["a"], ["b"], ["c"]],
}


def versions() -> dict[str, str]:
    return {"strands-agents": version("strands-agents")}


def start_log() -> None:
    """Print what Strands sends to Python's logging. log_hooks adds its hook events."""
    logging.basicConfig(stream=sys.stdout, format="%(levelname)s | %(name)s | %(message)s")
    logging.getLogger("strands").setLevel(logging.DEBUG)
    # This one repeats the whole tool list before every step.
    logging.getLogger("strands.tools.registry").setLevel(logging.INFO)


def log_hooks(hooks: HookRegistry) -> None:
    """Print each hook event's name and its plain fields, such as message and tool_use."""

    def write(event: Any) -> None:
        # "agent" and "invocation_state" hold live objects, not things to print.
        plain = {
            field.name: value
            for field in dataclasses.fields(event)
            if isinstance(value := getattr(event, field.name), str | int | float | dict | list)
            and field.name != "invocation_state"
        }
        line = {"event": type(event).__name__, **plain}
        sys.stdout.write(json.dumps(line, default=str) + "\n")

    for name, event_type in vars(events).items():
        if name.endswith("Event") and name not in ("HookEvent", "BaseHookEvent"):
            hooks.add_callback(event_type, write)


def run(ctx: Context, setup: str, scenario: str) -> None:
    result = _build(ctx, setup, scenario)("Do every step in order.")
    if scenario == "approval":
        _answer(ctx, setup, result)


def resume(ctx: Context, setup: str, scenario: str) -> None:
    # The same session id makes Strands reload what it saved.
    if scenario == "approval" and _requests(ctx).exists():
        _answer(ctx, setup, None)
        return
    result = _build(ctx, setup, scenario)("Continue.")
    if scenario == "approval":
        _answer(ctx, setup, result)


def _requests(ctx: Context) -> Path:
    """The approval request the person has open. It lives outside the framework."""
    return Path(ctx.state_dir) / "approval_request.json"


def _answer(ctx: Context, setup: str, result: Any) -> None:
    """The person answers yes. result is None if they were asked before the crash."""
    if result is not None:
        assert result.stop_reason == "interrupt", result.stop_reason
        _requests(ctx).write_text(json.dumps([i.id for i in result.interrupts]))
        crash_if(ctx, "ask", "saved")  # killed while waiting
    ids = json.loads(_requests(ctx).read_text())
    answers = [{"interruptResponse": {"interruptId": i, "response": "yes"}} for i in ids]
    try:
        _build(ctx, setup, "approval")(answers)
    except ValueError:
        # Strands refuses an answer it has already used: the crash came after the
        # approved step was saved, so only the rest of the task is left.
        _build(ctx, setup, "approval")("Continue.")


def _build(ctx: Context, setup: str, scenario: str) -> Agent | Graph:
    if scenario == "parallel":
        return _graph(ctx, setup)
    return _agent(ctx, setup, scenario)


def _session(ctx: Context, setup: str) -> SessionManager:
    if setup == "strands-file":
        return FileSessionManager(session_id=ctx.run_id, storage_dir=ctx.state_dir)
    # The recommended manager, with its default: save when the whole call ends.
    return SnapshotSessionManager(session_id=ctx.run_id, storage=LocalFileStorage(ctx.state_dir))


def _agent(ctx: Context, setup: str, scenario: str) -> Agent:
    plan = PLANS[scenario]
    agent = Agent(
        model=ScriptedModel(plan),
        tools=[
            _send_with_approval(ctx) if scenario == "approval" and step == "send"
            else _tool(ctx, step)
            for turn in plan
            for step in turn
        ],
        session_manager=_session(ctx, setup),
        callback_handler=None,
    )
    if ctx.log:
        log_hooks(agent.hooks)

    # Registered after the session manager's own hook, so it runs once Strands
    # has done whatever saving it does for the message with the tool result.
    def after_save(event: MessageAddedEvent) -> None:
        for step in finished_steps([event.message]):
            crash_if(ctx, step, "saved")

    agent.hooks.add_callback(MessageAddedEvent, after_save)
    return agent


def _send_with_approval(ctx: Context):
    @tool(name="send", description="Ask a person, then send.", context=True)
    def send(tool_context: ToolContext) -> str:
        act(ctx, "ask")  # tell the person that an answer is needed
        tool_context.interrupt("approval", reason="Send it?")
        return act(ctx, "send")

    return send


def _graph(ctx: Context, setup: str) -> Graph:
    """a, then fast and slow side by side, then join. One agent for each node."""
    builder = GraphBuilder()
    for step in ("a", "fast", "slow", "join"):
        worker = Agent(
            model=ScriptedModel([[step]]), tools=[_tool(ctx, step)], callback_handler=None
        )
        builder.add_node(worker, step)

    # In Python a Strands node runs when any parent finishes. The docs say to add
    # a condition like this one to make it wait for all of them.
    def both_done(state: GraphState, **kwargs: Any) -> bool:
        return {"fast", "slow"} <= {node.node_id for node in state.completed_nodes}

    builder.add_edge("a", "fast")
    builder.add_edge("a", "slow")
    builder.add_edge("fast", "join", condition=both_done)
    builder.add_edge("slow", "join", condition=both_done)
    builder.set_entry_point("a")
    builder.set_session_manager(_session(ctx, setup))
    graph = builder.build()
    if ctx.log:
        log_hooks(graph.hooks)

    def after_save(event: AfterNodeCallEvent) -> None:
        crash_if(ctx, event.node_id, "saved")

    # "After" events run their hooks in reverse, so the order has to be set for
    # this to come after the session manager's save.
    graph.hooks.add_callback(AfterNodeCallEvent, after_save, order=HookOrder.SDK_LAST)
    return graph


def _tool(ctx: Context, step: str):
    @tool(name=step, description=f"Do step {step}.")
    def do_step() -> str:
        return act(ctx, step)

    return do_step
