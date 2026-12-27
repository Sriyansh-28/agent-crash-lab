"""A fake Strands model that follows a fixed plan. No network, no cost.

It reads the conversation, finds which steps have a successful tool result, and
asks for the first group of steps that is not finished. A step whose result is an
error is asked for again: that is what "a model that retries failed steps" means.
"""

from collections.abc import AsyncGenerator, AsyncIterable
from typing import Any

from strands.models import Model
from strands.types.content import Messages
from strands.types.streaming import StreamEvent


def finished_steps(messages: Messages) -> set[str]:
    """Steps with a successful tool result. Tool use ids look like "a-1"."""
    return {
        block["toolResult"]["toolUseId"].split("-")[0]
        for message in messages
        for block in message["content"]
        if "toolResult" in block and block["toolResult"].get("status") == "success"
    }


class ScriptedModel(Model):
    def __init__(self, plan: list[list[str]]) -> None:
        """plan is a list of turns; each turn is the tools to call at once."""
        self.plan = plan

    def update_config(self, **model_config: Any) -> None:
        pass

    def get_config(self) -> dict[str, Any]:
        return {"model_id": "scripted"}

    def structured_output(self, *args: Any, **kwargs: Any) -> AsyncGenerator[Any, None]:
        raise NotImplementedError("the scripted model only calls tools")

    async def stream(
        self, messages: Messages, *args: Any, **kwargs: Any
    ) -> AsyncIterable[StreamEvent]:
        done = finished_steps(messages)
        turn = next((t for t in self.plan if not set(t) <= done), [])
        missing = [step for step in turn if step not in done]

        yield {"messageStart": {"role": "assistant"}}
        for step in missing:
            tool = {"name": step, "toolUseId": f"{step}-{len(messages)}"}
            yield {"contentBlockStart": {"start": {"toolUse": tool}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": "{}"}}}}
            yield {"contentBlockStop": {}}
        if not missing:
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": "all done"}}}
            yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use" if missing else "end_turn"}}
