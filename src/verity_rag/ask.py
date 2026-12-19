"""`python -m verity_rag.ask "question"`: the E0 baseline end to end (`make ask Q="…"`).

Embed the question, take the nearest chunks, ask the generator, and print the
answer, its sources, the model and the token counts.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from verity_rag.config import DEFAULT_CONFIG_PATH, experiment_path, load_settings
from verity_rag.db.session import connect
from verity_rag.generation.generator import Answer, generate, pages, source_label
from verity_rag.ingest.embed import SentenceTransformerEmbedder
from verity_rag.llm import LLMClient
from verity_rag.retrieval.rerank import CrossEncoderReranker
from verity_rag.retrieval.search import retrieve


def format_answer(answer: Answer) -> str:
    """The answer, then one line per source, then the model and token counts."""
    lines = [answer.text, "", "Sources:"]
    for position, chunk in enumerate(answer.sources, start=1):
        where = f" > {chunk.section_path}" if chunk.section_path else ""
        lines.append(f"  [{source_label(position)}] {chunk.title}{where}, {pages(chunk)}")
    completion = answer.completion
    usage = completion.usage
    tokens = "unknown"
    if usage is not None:
        tokens = f"{usage.input_tokens} in, {usage.output_tokens} out"
        if usage.reasoning_tokens is not None:
            tokens += f" ({usage.reasoning_tokens} reasoning)"
    cached = ", cached" if completion.cached else ""
    lines.extend(["", f"Model: {completion.model}{cached}. Tokens: {tokens}."])
    return "\n".join(lines) + "\n"


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Answer a question from the indexed corpus.")
    parser.add_argument("question")
    parser.add_argument("--experiment", "-e", help="e.g. E0: merge configs/experiments/E0.yaml")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if not args.question.strip():
        sys.stderr.write('Ask a question: make ask Q="..."\n')
        return 2
    root = Path.cwd()
    experiment = experiment_path(args.experiment, root) if args.experiment else None
    settings = load_settings(root / DEFAULT_CONFIG_PATH, experiment)
    embedder = SentenceTransformerEmbedder(settings.embedding)
    reranker = CrossEncoderReranker(settings.rerank) if settings.rerank.enabled else None
    with connect() as connection:
        chunks = retrieve(
            connection, embedder, args.question, settings.retrieval.dense_top_k, settings, reranker
        )
    if not chunks:
        sys.stderr.write("The index is empty: run make migrate and make ingest first.\n")
        return 1
    answer = generate(LLMClient(settings.llm), settings.generation, args.question, chunks, root)
    sys.stdout.write(format_answer(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
