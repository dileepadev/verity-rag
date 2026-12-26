"""The tools of agentic retrieval (docs/design.md §8.12): `search`, `read_section` and
`list_sections`. They only read the index.

Every passage a tool shows gets a short ID (P1, P2, ...), which the model uses to name
it. A search shows an excerpt of each passage, and only the heading of one that an
earlier result showed, to keep the conversation small. The answer is later written from
the whole passages.
"""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from openai.types.chat import ChatCompletionToolUnionParam

from verity_rag.config import AgentConfig
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.sections import Section


def _tool(name: str, description: str, **parameters: str) -> ChatCompletionToolUnionParam:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    key: {"type": "string", "description": text} for key, text in parameters.items()
                },
                "required": list(parameters),
                "additionalProperties": False,
            },
        },
    }


TOOLS: list[ChatCompletionToolUnionParam] = [
    _tool(
        "search",
        "Search all documents. Returns the best passages, each with its ID, document, "
        "section, pages, the date the document came into force, and an excerpt.",
        query="What to look for, in a few words or a short sentence.",
    ),
    _tool(
        "read_section",
        "Read a whole section of a document.",
        document="The document, as a search result names it.",
        section_path="The section, exactly as a search result or list_sections writes it.",
    ),
    _tool(
        "list_sections",
        "List a document's sections with their pages.",
        document="The document, as a search result names it.",
    ),
]


class SectionReader(Protocol):
    """Reads one index's sections."""

    def outline(self, document: str) -> list[Section]: ...

    def read(self, document: str, section_path: str) -> list[RetrievedChunk]: ...


@dataclass(slots=True)
class Toolbox:
    """Runs the tools and remembers every passage they showed."""

    search: Callable[[str], list[RetrievedChunk]]
    sections: SectionReader
    config: AgentConfig
    count_tokens: Callable[[str], int]
    found: dict[str, RetrievedChunk] = field(default_factory=dict)  # by ID, as first shown

    def run(self, name: str, arguments: str) -> str:
        """The tool's result as text. A call the model got wrong returns what was wrong,
        so that it can try again."""
        try:
            values = json.loads(arguments)
        except json.JSONDecodeError:
            return "The arguments aren't valid JSON."
        match name, values:
            case "search", {"query": str(query)} if query.strip():
                return self._search(query)
            case "read_section", {"document": str(document), "section_path": str(path)}:
                return self._read(document, path)
            case "list_sections", {"document": str(document)}:
                return self._list(document)
        return f"No tool {name!r} with these arguments."

    def _search(self, query: str) -> str:
        chunks = self.search(query)
        if not chunks:
            return "Nothing found."
        return "\n\n".join(self._result(chunk, query) for chunk in chunks)

    def _result(self, chunk: RetrievedChunk, query: str) -> str:
        if any(known.chunk_id == chunk.chunk_id for known in self.found.values()):
            return f"{self._heading(chunk)}\n(already shown)"
        return f"{self._heading(chunk)}\n{excerpt(chunk.content, query, self.config.excerpt_words)}"

    def _read(self, document: str, path: str) -> str:
        chunks = self.sections.read(document, path)
        if not chunks:
            return f"No section {path!r} in {document!r}. list_sections shows its sections."
        return self._within_limit([f"{self._heading(c)}\n{c.content}" for c in chunks], "\n\n")

    def _list(self, document: str) -> str:
        sections = self.sections.outline(document)
        if not sections:
            return f"No document {document!r}. Use the name from a search result."
        return self._within_limit([f"{s.path} (p. {s.page_start})" for s in sections], "\n")

    def _heading(self, chunk: RetrievedChunk) -> str:
        parts = [chunk.source_id, chunk.section_path, f"pp. {chunk.page_start}-{chunk.page_end}"]
        if chunk.effective_date:
            parts.append(f"in force from {chunk.effective_date.isoformat()}")
        return f"[{self._name(chunk)}] " + " | ".join(part for part in parts if part)

    def _name(self, chunk: RetrievedChunk) -> str:
        """The passage's ID; the same passage keeps its ID in every result."""
        for name, known in self.found.items():
            if known.chunk_id == chunk.chunk_id:
                return name
        name = f"P{len(self.found) + 1}"
        self.found[name] = chunk
        return name

    def _within_limit(self, items: Sequence[str], separator: str) -> str:
        """The items from the first on, until the limit; at least one."""
        shown: list[str] = []
        used = 0
        for item in items:
            used += self.count_tokens(item)
            if shown and used > self.config.section_tokens:
                shown.append(f"({len(items) - len(shown)} more not shown: search instead)")
                break
            shown.append(item)
        return separator.join(shown)


def excerpt(content: str, query: str, words: int) -> str:
    """The run of `words` words that shares the most words with the query (the first of
    several equal ones), so that a long passage shows why it was found."""
    tokens = content.split()
    if len(tokens) <= words:
        return " ".join(tokens)
    wanted = {word for word in _words(query) if len(word) > 3}
    hits = [bool(wanted.intersection(_words(token))) for token in tokens]
    start = max(range(len(tokens) - words + 1), key=lambda n: sum(hits[n : n + words]))
    before = "... " if start else ""
    after = " ..." if start + words < len(tokens) else ""
    return before + " ".join(tokens[start : start + words]) + after


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())
