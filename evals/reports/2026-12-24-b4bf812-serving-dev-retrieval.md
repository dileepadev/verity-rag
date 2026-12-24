# Eval report: serving, dev split

Run `serving-dev-retrieval-b4bf812-f3ecaabb`, started 2026-12-24T09:40:35+00:00.

## Metrics

105 of 105 questions. Intervals: 95% bootstrap, 1000 resamples of questions. Retrieval is scored on answerable questions with gold evidence. Retrieval only: no answers, so no answer metrics.

| Metric | Value | 95% interval | n |
| --- | --- | --- | --- |
| Recall@5 | 0.637 | 0.535 to 0.731 | 82 |
| Recall@10 | 0.768 | 0.681 to 0.852 | 82 |
| MRR@10 | 0.523 | 0.441 to 0.610 | 82 |
| nDCG@10 | 0.423 | 0.356 to 0.490 | 82 |
| Faithfulness | n/a | n/a | 0 |
| Citation precision | n/a | n/a | 0 |
| Citation recall | n/a | n/a | 0 |
| Answer correctness (uncalibrated judge) | n/a | n/a | 0 |
| Abstention precision | n/a | n/a | 0 |
| Abstention recall | n/a | n/a | 0 |
| Abstention F1 | n/a | n/a | 0 |
| False-refusal rate | n/a | n/a | 0 |
| Retrieval latency p50 | 3.25 s | n/a | 105 |
| Retrieval latency p95 | 3.77 s | n/a | 105 |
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
| factoid | 19 | 0.912 | n/a |
| false_premise | 9 | 0.611 | n/a |
| multi_hop | 15 | 0.647 | n/a |
| numeric_conditional | 20 | 0.750 | n/a |
| out_of_scope | 3 | n/a | n/a |
| paraphrase | 13 | 0.788 | n/a |
| table_lookup | 6 | 0.861 | n/a |
| unanswerable | 20 | n/a | n/a |

## Failures for error analysis

0 questions with a verdict other than `yes`. The tag is what the numbers show (R1: no gold evidence retrieved; R2: retrieved below the cutoff; A1: false refusal; A2: answered a question with no answer); `?` is for the maintainer to tag.

None.

## Run metadata

- Commit: `b4bf812e9c50bf6f9045e8b36bc1a6556fcea6e7`
- Config hash: `a68de287c80c`; inputs hash: `f3ecaabbc576`
- Dataset: `evals/datasets/golden_v1.jsonl`, version v1, SHA-256 `78d1245a7e67`
- Models: generator `openai/gpt-oss-120b`, judge `qwen/qwen3.8-27b`, small `openai/gpt-oss-20b`; embeddings `BAAI/bge-m3`
- Chunker: `structure-512-v1+ctx`; retrieval depth 50, top 8 sent to the generator
- Prompts: `src/verity_rag/generation/prompts/answer_v2.md` (4f70a407417d), `evals/judges/judge_v1.md` (6af4347be5c5), `src/verity_rag/verification/prompts/verify_v1.md` (05a241e15eb4)
