"""LangGraph: run a graph with a checkpointer, and resume it on the same thread id.

These setups are not in the grid in cases.py, so the saved results stay as they
were. Run one case at a time, for example:
python -m crashlab three_steps langgraph-default c:after SIGKILL
"""

import operator
import sqlite3
import sys
import time
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from crashlab.action import Context, act, crash_if

# When LangGraph saves, for each setup we test.
DURABILITY = {
    # In the background while the next step starts, so a kill can beat the save and
    # a finished step can run again.
    "langgraph-default": "async",
    "langgraph-sync": "sync",  # before the next step starts
    "langgraph-exit": "exit",  # only when the whole call ends
}

# scenario -> its edges. A list of parents means "wait for all of them".
THREE_STEPS = [(START, "a"), ("a", "b"), ("b", "c")]
EDGES: dict[str, list[tuple[Any, str]]] = {
    "three_steps": THREE_STEPS,
    "killed_twice": THREE_STEPS,
    "parallel": [(START, "a"), ("a", "fast"), ("a", "slow"), (["fast", "slow"], "join")],
}


class State(TypedDict):
    done: Annotated[list[str], operator.add]


def versions() -> dict[str, str]:
    return {"langgraph": version("langgraph")}


def start_log() -> None:
    """Nothing to switch on: play() prints LangGraph's own debug stream."""


def run(ctx: Context, setup: str, scenario: str) -> None:
    play(ctx, setup, _graph(ctx, scenario), {"done": []})


# play() resumes when it finds a checkpoint, so both attempts are started the same way.
resume = run


def play(ctx: Context, setup: str, graph: StateGraph, start: dict[str, Any]) -> None:
    """Run the graph from start, or resume it if an earlier attempt saved something."""
    app, saver = _compile(ctx, graph)
    config: Any = {"configurable": {"thread_id": ctx.run_id}}
    # None means "carry on from the last checkpoint". If the process was killed
    # before the first save there is none, so a user can only start again.
    saved = saver.get(config) is not None
    stream = app.stream(
        None if saved else start, config,
        stream_mode="debug", durability=DURABILITY[setup],  # type: ignore[arg-type]
    )
    for chunk in stream:
        if ctx.log:
            sys.stdout.write(f"{chunk}\n")
        if chunk["type"] == "task_result":
            step = chunk["payload"]["name"]
            if ctx.crash_at == f"{step}:saved" and setup != "langgraph-exit":
                saver.wait_for(chunk["payload"]["id"])
                time.sleep(0.1)  # a checkpoint may follow, also saved in the background
            crash_if(ctx, step, "saved")


class Saver(SqliteSaver):
    """SqliteSaver that can say when a task's result has reached the disk.

    LangGraph saves on another thread, so without this "saved" would be a guess.
    """

    def wait_for(self, task_id: str) -> None:
        query = "SELECT 1 FROM writes WHERE task_id = ?"
        while True:
            with self.lock:
                if self.conn.execute(query, (task_id,)).fetchone():
                    return
            time.sleep(0.01)


def _compile(ctx: Context, graph: StateGraph) -> tuple[CompiledStateGraph, Saver]:
    Path(ctx.state_dir).mkdir(parents=True, exist_ok=True)
    saver = Saver(sqlite3.connect(f"{ctx.state_dir}/graph.db", check_same_thread=False))
    return graph.compile(checkpointer=saver), saver


def _graph(ctx: Context, scenario: str) -> StateGraph:
    graph = StateGraph(State)
    for step in dict.fromkeys(child for _, child in EDGES[scenario]):
        graph.add_node(step, _node(ctx, step))
    for parent, child in EDGES[scenario]:
        graph.add_edge(parent, child)
    return graph


def _node(ctx: Context, step: str):
    def node(state: State) -> State:
        act(ctx, step)
        return {"done": [step]}

    return node
