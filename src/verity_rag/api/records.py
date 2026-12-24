"""What the API stores about answered questions, and the ratings people give them
(docs/design.md §9, §15). Every text is redacted first."""

import psycopg

from verity_rag.api.schemas import DoneEvent, FeedbackRequest
from verity_rag.privacy import redact


def save_query(
    connection: psycopg.Connection, question: str, done: DoneEvent, model: str, config_hash: str
) -> None:
    usage = done.usage
    connection.execute(
        """
        INSERT INTO queries (trace_id, question_redacted, mode, reason, answer, abstained,
                             abstain_gate, model, input_tokens, output_tokens, latency_ms,
                             ttft_ms, config_hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            done.trace_id,
            redact(question),
            done.mode,
            done.reason,
            redact(done.answer) if done.answer is not None else None,
            done.abstained,
            done.gate,
            model,
            usage.input_tokens if usage else None,
            usage.output_tokens if usage else None,
            done.latency_ms,
            done.ttft_ms,
            config_hash,
        ),
    )


def save_feedback(connection: psycopg.Connection, feedback: FeedbackRequest) -> bool:
    """Store a rating; a second one for the same answer replaces the first. False when
    there is no such answer, e.g. because it is older than the retention period."""
    row = connection.execute(
        """
        INSERT INTO feedback (query_id, rating, reason, comment)
        SELECT id, %(rating)s, %(reason)s, %(comment)s FROM queries WHERE trace_id = %(trace_id)s
        ON CONFLICT (query_id) DO UPDATE
          SET rating = excluded.rating, reason = excluded.reason,
              comment = excluded.comment, created_at = now()
        RETURNING rating
        """,
        {
            "trace_id": feedback.trace_id,
            "rating": 1 if feedback.rating == "up" else -1,
            "reason": feedback.reason,
            "comment": redact(feedback.comment) if feedback.comment else None,
        },
    ).fetchone()
    return row is not None


def page_count(connection: psycopg.Connection, document_id: str) -> int | None:
    """How many pages a document has; None when it isn't in the corpus."""
    row = connection.execute(
        "SELECT coalesce(page_count, 0) FROM documents WHERE source_id = %s", (document_id,)
    ).fetchone()
    return row[0] if row else None
