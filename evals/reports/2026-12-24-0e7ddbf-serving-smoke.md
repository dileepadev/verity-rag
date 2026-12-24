# Eval report: serving, smoke split

Run `serving-smoke-0e7ddbf-212fd154`, started 2026-12-24T09:48:45+00:00.

## Metrics

105 of 105 questions. Intervals: 95% bootstrap, 1000 resamples of questions. Retrieval is scored on answerable questions with gold evidence. Answers: the 20 smoke questions only.

| Metric | Value | 95% interval | n |
| --- | --- | --- | --- |
| Recall@5 | 0.637 | 0.535 to 0.731 | 82 |
| Recall@10 | 0.768 | 0.681 to 0.852 | 82 |
| MRR@10 | 0.523 | 0.441 to 0.610 | 82 |
| nDCG@10 | 0.423 | 0.356 to 0.490 | 82 |
| Faithfulness | n/a | n/a | 0 |
| Citation precision | n/a | n/a | 0 |
| Citation recall | 0.586 | 0.320 to 0.833 | 16 |
| Answer correctness (uncalibrated judge) | 0.750 | 0.575 to 0.925 | 20 |
| Abstention precision | 0.667 | 0.250 to 1.000 | 6 |
| Abstention recall | 1.000 | 1.000 to 1.000 | 4 |
| Abstention F1 | 0.800 | 0.400 to 1.000 | 20 |
| False-refusal rate | 0.125 | 0.000 to 0.333 | 16 |
| Retrieval latency p50 | 3.43 s | n/a | 105 |
| Retrieval latency p95 | 6.94 s | n/a | 105 |
| Latency p50 | 7.67 s | n/a | 16 |
| Latency p95 | 17.09 s | n/a | 16 |
| Tokens per query, mean | 3,646 | n/a | 16 |
| Tokens per query, p95 | 4,062 | n/a | 16 |
| Tokens per query, max | 4,107 | n/a | 16 |

Latency counts only answers the LLM cache didn't serve, and includes any wait for the free plan's rate-limit retries. Eval run tokens: generator 58,341, judge 6,459.

## Answer verdicts

| Verdict | Questions |
| --- | --- |
| yes | 14 |
| partial | 2 |
| no | 4 |
| no verdict (judge error) | 0 |

## By category

| Category | Questions | Recall@10 | Answer correctness |
| --- | --- | --- | --- |
| factoid | 19 | 0.912 | 1.000 |
| false_premise | 9 | 0.611 | 1.000 |
| multi_hop | 15 | 0.647 | 0.500 |
| numeric_conditional | 20 | 0.750 | 0.500 |
| out_of_scope | 3 | n/a | n/a |
| paraphrase | 13 | 0.788 | 0.250 |
| table_lookup | 6 | 0.861 | 1.000 |
| unanswerable | 20 | n/a | 1.000 |

## Failures for error analysis

6 questions with a verdict other than `yes`. The tag is what the numbers show (R1: no gold evidence retrieved; R2: retrieved below the cutoff; A1: false refusal; A2: answered a question with no answer; cut-off: the answer hit the output token limit); `?` is for the maintainer to tag.

| Question | Category | Verdict | Tag | Judge notes |
| --- | --- | --- | --- | --- |
| q015 | multi_hop | partial | ? | The system answer correctly details the surcharge percentages but omits the critical legal consequences mentioned in the gold answer, such as recovery as a debt to the State, seizure of property, and criminal penalties (fine/imprisonment). |
| q041 | numeric_conditional | no | A1 | declined a question that has an answer |
| q048 | paraphrase | partial | ? | The system answer correctly states the 10-day limit but misses the condition that no woman may be made to work at night against her will. |
| q051 | numeric_conditional | no | R1 | The system answer incorrectly states there is no deadline, whereas the gold answer specifies a six-month limit, making the system's factual claim wrong. |
| q071 | multi_hop | no | A1 | declined a question that has an answer |
| q120 | paraphrase | no | R1 | The system answer incorrectly identifies the enforcing body as a 'labour tribunal' or generic 'court' and describes a criminal conviction process, whereas the gold answer specifies petitioning the Magistrate's Court for a civil order to recover the amount like a fine. |

## Run metadata

- Commit: `0e7ddbf12cb8b2d0e9a90bd7b23ad7291e16f414`
- Config hash: `538773560bd9`; inputs hash: `212fd1545946`
- Dataset: `evals/datasets/golden_v1.jsonl`, version v1, SHA-256 `78d1245a7e67`
- Models: generator `openai/gpt-oss-120b`, judge `qwen/qwen3.8-27b`, small `openai/gpt-oss-20b`; embeddings `BAAI/bge-m3`
- Chunker: `structure-512-v1+ctx`; retrieval depth 50, top 8 sent to the generator
- Prompts: `src/verity_rag/generation/prompts/answer_v3.md` (02fef6385cb7), `evals/judges/judge_v1.md` (6af4347be5c5), `src/verity_rag/generation/prompts/system_v3.md` (09d225680756), `src/verity_rag/verification/prompts/verify_v1.md` (05a241e15eb4)
