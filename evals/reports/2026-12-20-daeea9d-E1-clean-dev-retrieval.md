# Eval report: E1-clean, dev split

Run `E1-clean-dev-retrieval-daeea9d-5f153df0`, started 2026-12-20T09:28:02+00:00.

## Metrics

35 of 35 questions. Intervals: 95% bootstrap, 1000 resamples of questions. Retrieval is scored on answerable questions with gold evidence. Retrieval only: no answers, so no answer metrics.

| Metric | Value | 95% interval | n |
| --- | --- | --- | --- |
| Recall@5 | 0.644 | 0.468 to 0.811 | 28 |
| Recall@10 | 0.680 | 0.501 to 0.833 | 28 |
| MRR@10 | 0.582 | 0.411 to 0.739 | 28 |
| nDCG@10 | 0.458 | 0.327 to 0.597 | 28 |
| Answer correctness (uncalibrated judge) | n/a | n/a | 0 |
| Abstention precision | n/a | n/a | 0 |
| Abstention recall | n/a | n/a | 0 |
| Abstention F1 | n/a | n/a | 0 |
| False-refusal rate | n/a | n/a | 0 |
| Latency p50 | n/a | n/a | 0 |
| Latency p95 | n/a | n/a | 0 |
| Tokens per query, mean | n/a | n/a | 0 |
| Tokens per query, p95 | n/a | n/a | 0 |
| Tokens per query, max | n/a | n/a | 0 |

Latency counts only answers the LLM cache didn't serve, and includes any wait for the free plan's rate-limit retries. Eval run tokens: generator 0, judge 0.

## Answer verdicts

| Verdict | Questions |
| --- | --- |
| yes | 0 |
| partial | 0 |
| no | 0 |
| no verdict (judge error) | 0 |

## By category

| Category | Questions | Recall@10 | Answer correctness |
| --- | --- | --- | --- |
| factoid | 7 | 0.714 | n/a |
| false_premise | 3 | 0.611 | n/a |
| multi_hop | 3 | 0.733 | n/a |
| numeric_conditional | 8 | 0.625 | n/a |
| paraphrase | 5 | 0.800 | n/a |
| table_lookup | 2 | 0.500 | n/a |
| unanswerable | 7 | n/a | n/a |

## Failures for error analysis

0 questions with a verdict other than `yes`. The tag is what the numbers show (R1: no gold evidence retrieved; R2: retrieved below the cutoff; A1: false refusal; A2: answered a question with no answer); `?` is for the maintainer to tag.

None.

## Run metadata

- Commit: `daeea9deeb52afe9d29f765388972d87fba039bc`
- Config hash: `41c36109ceb8`; inputs hash: `5f153df0dd93`
- Dataset: `evals/datasets/golden_v0.jsonl`, version v0, SHA-256 `42b8528d558f`
- Models: generator `openai/gpt-oss-120b`, judge `qwen/qwen3.8-27b`; embeddings `BAAI/bge-m3`
- Chunker: `structure-512-v1+clean`; retrieval depth 50, top 8 sent to the generator
- Prompts: `src/verity_rag/generation/prompts/answer_v2.md` (4f70a407417d), `evals/judges/judge_v1.md` (6af4347be5c5)
