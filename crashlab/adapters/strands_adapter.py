"""Strands: run an agent, and resume it with its own session manager."""

from importlib.metadata import version

from strands import Agent, tool
from strands.hooks import MessageAddedEvent
from strands.session.file_session_manager import FileSessionManager

from crashlab.action import Context, act, crash_if
from crashlab.scripted_model import ScriptedModel, finished_steps

# Each scenario is the scripted model's plan: a list of turns, each a list of tools.
PLANS = {"three_steps": [["a"], ["b"], ["c"]]}


def versions() -> dict[str, str]:
    return {"strands-agents": version("strands-agents")}


def run(ctx: Context, setup: str, scenario: str) -> None:
    _agent(ctx, scenario)("Do every step in order.")


def resume(ctx: Context, setup: str, scenario: str) -> None:
    # The same session id makes Strands reload the saved messages.
    _agent(ctx, scenario)("Continue.")


def _agent(ctx: Context, scenario: str) -> Agent:
    plan = PLANS[scenario]
    agent = Agent(
        model=ScriptedModel(plan),
        tools=[_tool(ctx, step) for turn in plan for step in turn],
        session_manager=FileSessionManager(session_id=ctx.run_id, storage_dir=ctx.state_dir),
        callback_handler=None,
    )

    # Registered after the session manager's own hook, so it runs once the
    # message holding the tool result is already on disk.
    def after_save(event: MessageAddedEvent) -> None:
        for step in finished_steps([event.message]):
            crash_if(ctx, step, "saved")

    agent.hooks.add_callback(MessageAddedEvent, after_save)
    return agent


def _tool(ctx: Context, step: str):
    @tool(name=step, description=f"Do step {step}.")
    def do_step() -> str:
        return act(ctx, step)

    return do_step
