"""Agentic retrieval (docs/design.md §8.12, E9): a model searches in steps with the tools
in `tools.py`, then names the passages that answer the question.

It replaces the retrieval step only. The passages go through the same gates, the same
generator prompt and the same verifier as the fixed pipeline's (`generation/pipeline.py`),
so the two modes differ in how passages are found and in nothing else.

The loop stops when the model replies without asking for a tool, or after a budget: at
most `max_tool_calls` tool calls and `context_tokens` of tool results. The model is told
when the budget is used up and gets one more turn to choose. A reply the provider rejects
is asked for again, up to `retries` times in all.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import openai
from openai.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageParam,
    ChatCompletionToolUnionParam,
)

from verity_rag.config import AgentConfig
from verity_rag.llm import Completion, LLMError
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.tools import TOOLS, Toolbox

logger = logging.getLogger(__name__)

NOTHING = "NO_ANSWER"
_LAST = "\n\nNo tool calls left. Reply now with the passage IDs, or NO_ANSWER."
_REJECTED = (
    "Your last reply was rejected, because its tool call was not valid. Call one of the tools "
    "you were given, with valid JSON arguments, or reply with the passage IDs or NO_ANSWER."
)


class ToolClient(Protocol):
    """The part of `LLMClient` the agent uses."""

    def complete(
        self,
        role: str,
        messages: Sequence[ChatCompletionMessageParam],
        tools: Sequence[ChatCompletionToolUnionParam] = (),
    ) -> Completion: ...


@dataclass(slots=True)
class Search:
    """What the agent did: the passages it chose, the others it saw, and its calls."""

    chosen: list[RetrievedChunk] = field(default_factory=list)  # best first
    others: list[RetrievedChunk] = field(default_factory=list)  # in the order they were shown
    declined: bool = False  # it found that the documents don't answer the question
    tools: list[str] = field(default_factory=list)  # the names of the tools it ran, in order
    completions: list[Completion] = field(default_factory=list)
    rejected: int = 0  # replies the provider rejected


def gather(
    client: ToolClient, config: AgentConfig, question: str, toolbox: Toolbox, root: Path = Path()
) -> Search:
    """Let the model search until it names its passages or uses up its budget."""
    rules = (root / config.prompt).read_text(encoding="utf-8")
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": rules.replace("{max_tool_calls}", str(config.max_tool_calls)),
        },
        {"role": "user", "content": question.strip()},
    ]
    search = Search()
    reply = ""
    used = 0  # tokens of tool results
    while True:
        try:
            completion = client.complete(config.role, messages, TOOLS)
        except (openai.BadRequestError, LLMError) as error:
            # Groq rejects a tool call it can't parse. Say so and ask again; after the last
            # retry, go on with what was found so far.
            search.rejected += 1
            logger.warning("The agent's reply was rejected: %s", type(error).__name__)
            if search.rejected > config.retries:
                break
            messages.append({"role": "user", "content": _REJECTED})
            continue
        search.completions.append(completion)
        if not completion.tool_calls or _spent(search, config, used):
            reply = completion.text
            break
        messages.append(_as_message(completion))
        for call in completion.tool_calls:
            result = ""
            if len(search.tools) < config.max_tool_calls:
                result = toolbox.run(call.name, call.arguments)
                search.tools.append(call.name)
                used += toolbox.count_tokens(result)
            if _spent(search, config, used):
                result += _LAST
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result.strip()})
    _choose(search, reply, toolbox)
    return search


def _spent(search: Search, config: AgentConfig, used: int) -> bool:
    return len(search.tools) >= config.max_tool_calls or used >= config.context_tokens


def _as_message(completion: Completion) -> ChatCompletionAssistantMessageParam:
    """The model's turn, as the next request has to repeat it."""
    return {
        "role": "assistant",
        "content": completion.text,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in completion.tool_calls
        ],
    }


def _choose(search: Search, reply: str, toolbox: Toolbox) -> None:
    """Read the reply: passage IDs, or the marker. A reply with neither chooses nothing,
    and every passage it saw stays a candidate."""
    names = [
        name for name in dict.fromkeys(re.findall(r"\bP\d+\b", reply)) if name in toolbox.found
    ]
    search.declined = not names and NOTHING in reply
    search.chosen = [toolbox.found[name] for name in names]
    search.others = [chunk for name, chunk in toolbox.found.items() if name not in names]
