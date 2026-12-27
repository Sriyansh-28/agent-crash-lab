"""An Agent with no model uses a paid one: Bedrock in Strands, OpenAI in CrewAI.

So every Agent(...) in this repo must name its model. Strands calls the argument
model=, CrewAI calls it llm=.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent


def agents_without_model(source: str) -> list[int]:
    """Line numbers of every Agent(...) call that does not name its model."""
    tree = ast.parse(source)
    from_crewai = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "crewai"
        and "Agent" in [name.name for name in node.names]
        for node in ast.walk(tree)
    )
    needed = "llm" if from_crewai else "model"
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", "")) == "Agent"
        and needed not in [keyword.arg for keyword in node.keywords]
    ]


def test_the_check_itself_works() -> None:
    assert agents_without_model("Agent(tools=[])") == [1]
    assert agents_without_model("strands.Agent()") == [1]
    assert agents_without_model("Agent(llm=m)") == [1]
    assert agents_without_model("Agent(model=m)") == []
    assert agents_without_model("from crewai import Agent\nAgent(role='x')") == [2]
    assert agents_without_model("from crewai import Agent\nAgent(llm=m)") == []


def test_every_agent_names_its_model() -> None:
    files = [f for f in ROOT.rglob("*.py") if ".venv" not in f.parts]
    assert files
    bad = [f"{f}:{line}" for f in files for line in agents_without_model(f.read_text("utf-8"))]
    assert not bad, f"Agent( without a model: {bad}"
