"""Context assembly (docs/design.md §8.5 step 7): the retrieved chunks become the
generator's sources.

Chunks are taken in rank order. A chunk from the same document and section as a
source already taken, on the same or a neighbouring page, is merged into it, so
a section split across chunks reads as one passage. A chunk that would take the
sources past the token budget is skipped. The sources are then placed with the
strongest first and last, and the weaker in the middle, because models attend
less to the middle of a long context: ranks 1 2 3 4 5 are placed 1 3 5 4 2.
"""

import dataclasses
from collections.abc import Callable, Sequence

from verity_rag.retrieval.dense import RetrievedChunk


def assemble(
    chunks: Sequence[RetrievedChunk], budget_tokens: int, count_tokens: Callable[[str], int]
) -> list[RetrievedChunk]:
    """The sources, merged and within `budget_tokens`, in the order they are labelled."""
    taken: list[RetrievedChunk] = []
    used = 0
    for chunk in chunks:
        position = next((i for i, kept in enumerate(taken) if _adjacent(kept, chunk)), None)
        if position is None:
            size = count_tokens(chunk.content)
            if used + size <= budget_tokens:
                taken.append(chunk)
                used += size
            continue
        merged = _merge(taken[position], chunk)
        size = count_tokens(merged.content) - count_tokens(taken[position].content)
        if used + size <= budget_tokens:
            taken[position] = merged
            used += size
    return both_ends(taken)


def both_ends[T](ranked: Sequence[T]) -> list[T]:
    """Strongest first and last: 1 2 3 4 5 becomes 1 3 5 4 2."""
    return [*ranked[0::2], *reversed(ranked[1::2])]


def _adjacent(kept: RetrievedChunk, chunk: RetrievedChunk) -> bool:
    return (
        kept.source_id == chunk.source_id
        and kept.section_path == chunk.section_path
        and chunk.page_start <= kept.page_end + 1
        and chunk.page_end >= kept.page_start - 1
    )


def _merge(kept: RetrievedChunk, chunk: RetrievedChunk) -> RetrievedChunk:
    """One passage over both, in page order; it keeps the stronger chunk's scores."""
    first, second = (chunk, kept) if chunk.page_start < kept.page_start else (kept, chunk)
    return dataclasses.replace(
        kept,
        chunk_id=f"{kept.chunk_id}+{chunk.chunk_id}",
        content=f"{first.content}\n{second.content}",
        page_start=min(kept.page_start, chunk.page_start),
        page_end=max(kept.page_end, chunk.page_end),
    )
