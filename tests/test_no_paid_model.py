"""Strands uses paid Amazon Bedrock when an Agent has no model. Forbid that."""

import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent


def agents_without_model(source: str) -> list[int]:
    """Line numbers of every Agent(...) call that has no model= argument."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", "")) == "Agent"
        and "model" not in [keyword.arg for keyword in node.keywords]
    ]


def test_the_check_itself_works() -> None:
    assert agents_without_model("Agent(tools=[])") == [1]
    assert agents_without_model("strands.Agent()") == [1]
    assert agents_without_model("Agent(model=m)") == []


def test_every_agent_names_its_model() -> None:
    files = [f for f in ROOT.rglob("*.py") if ".venv" not in f.parts]
    assert files
    bad = [f"{f}:{line}" for f in files for line in agents_without_model(f.read_text("utf-8"))]
    assert not bad, f"Agent( without model=: {bad}"
