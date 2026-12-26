"""The router (docs/design.md §8.12): which questions go to agentic retrieval.

A question that asks for two things at once usually needs passages from two places, which
is what searching in steps is for. The rule reads only the question's wording, so it costs
no LLM call and always gives the same answer.
"""

import re

# "..., and how is it calculated?", "... or to whom?": a second question after a conjunction.
_SECOND_QUESTION = re.compile(
    r"\b(?:and|or),?\s+(?:to\s+|by\s+|from\s+|for\s+|in\s+)?"
    r"(?:what|which|who|whom|whose|when|where|why|how"
    r"|do|does|did|is|are|was|were|can|could|must|should|will|has|have)\b",
    re.IGNORECASE,
)


def asks_several_things(question: str) -> bool:
    """Whether the question asks for more than one thing."""
    return question.count("?") > 1 or _SECOND_QUESTION.search(question) is not None
