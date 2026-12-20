"""Query rewrite with the small model (docs/design.md §8.5 step 1, experiment E5).

The model expands abbreviations, uses the law's words and splits a question that
asks several things into sub-queries. Retrieval then searches for the question
and each query, and fuses the lists by Reciprocal Rank Fusion; the reranker still
reads the original question. A question shorter than `min_words` words is a
keyword query and is not rewritten. A reply that cannot be read falls back to the
question alone, so a rewrite never loses the original search.
"""

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import RewriteConfig
from verity_rag.llm import Completion

logger = logging.getLogger(__name__)


class CompletionClient(Protocol):
    """The part of `LLMClient` the rewriter uses."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion: ...


@dataclass(frozen=True, slots=True)
class Rewriter:
    """Rewrites questions with the configured role and prompt."""

    client: CompletionClient
    config: RewriteConfig
    root: Path = Path()

    def queries(self, question: str) -> list[str]:
        """The question, then up to `max_queries` rewritten queries, without repeats."""
        if len(question.split()) < self.config.min_words:
            return [question]
        template = (self.root / self.config.prompt).read_text(encoding="utf-8")
        prompt = template.replace("{max_queries}", str(self.config.max_queries)).replace(
            "{question}", question.strip()
        )
        completion = self.client.complete(self.config.role, [{"role": "user", "content": prompt}])
        rewritten = parse_queries(completion.text)[: self.config.max_queries]
        if not rewritten:
            logger.warning("Unreadable rewrite reply; searching the question alone")
        unique = dict.fromkeys(q.strip() for q in [question, *rewritten] if q.strip())
        return list(unique)


def parse_queries(text: str) -> list[str]:
    """The `queries` list from the reply's JSON, or [] when there is none."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        return []
    try:
        found = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    queries = found.get("queries") if isinstance(found, dict) else None
    if not isinstance(queries, list):
        return []
    return [query for query in queries if isinstance(query, str) and query.strip()]
