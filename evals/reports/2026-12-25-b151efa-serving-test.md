# Eval report: serving, test split

Run `serving-test-b151efa-097c7494`, started 2026-12-25T02:57:45+00:00.

## Metrics

45 of 45 questions. Intervals: 95% bootstrap, 1000 resamples of questions. Retrieval is scored on answerable questions with gold evidence.

| Metric | Value | 95% interval | n |
| --- | --- | --- | --- |
| Recall@5 | 0.879 | 0.782 to 0.962 | 35 |
| Recall@10 | 0.914 | 0.823 to 0.986 | 35 |
| MRR@10 | 0.738 | 0.627 to 0.854 | 35 |
| nDCG@10 | 0.566 | 0.480 to 0.653 | 35 |
| Faithfulness | n/a | n/a | 0 |
| Citation precision | n/a | n/a | 0 |
| Citation recall | 0.881 | 0.762 to 0.976 | 35 |
| Answer correctness (uncalibrated judge) | 0.600 | 0.478 to 0.711 | 45 |
| Abstention precision | 0.562 | 0.312 to 0.818 | 16 |
| Abstention recall | 0.900 | 0.667 to 1.000 | 10 |
| Abstention F1 | 0.692 | 0.444 to 0.875 | 45 |
| False-refusal rate | 0.200 | 0.079 to 0.333 | 35 |
| Retrieval latency p50 | 7.12 s | n/a | 45 |
| Retrieval latency p95 | 11.44 s | n/a | 45 |
| Latency p50 | 24.77 s | n/a | 31 |
| Latency p95 | 38.69 s | n/a | 31 |
| Tokens per query, mean | 3,733 | n/a | 32 |
| Tokens per query, p95 | 4,333 | n/a | 32 |
| Tokens per query, max | 4,521 | n/a | 32 |

Latency counts only answers the LLM cache didn't serve, and includes any wait for the free plan's rate-limit retries. Eval run tokens: generator 119,448, judge 12,803.

## Answer verdicts

| Verdict | Questions |
| --- | --- |
| yes | 21 |
| partial | 12 |
| no | 12 |
| no verdict (judge error) | 0 |

## By category

| Category | Questions | Recall@10 | Answer correctness |
| --- | --- | --- | --- |
| factoid | 7 | 0.857 | 0.714 |
| false_premise | 3 | 1.000 | 0.333 |
| multi_hop | 6 | 0.667 | 0.250 |
| numeric_conditional | 10 | 1.000 | 0.500 |
| out_of_scope | 1 | n/a | 1.000 |
| paraphrase | 6 | 1.000 | 0.667 |
| table_lookup | 3 | 1.000 | 0.500 |
| unanswerable | 9 | n/a | 0.889 |

## Failures for error analysis

24 questions with a verdict other than `yes`. The tag is what the numbers show (R1: no gold evidence retrieved; R2: retrieved below the cutoff; A1: false refusal; A2: answered a question with no answer; cut-off: the answer hit the output token limit); `?` is for the maintainer to tag.

| Question | Category | Verdict | Tag | Judge notes |
| --- | --- | --- | --- | --- |
| q002 | multi_hop | partial | ? | The system answer misses the specific situation where a member loses work in certain public corporations or converted government undertakings (e.g., retrenchment or dissolution), which is included in the gold answer. |
| q005 | factoid | no | A1 | declined a question that has an answer |
| q010 | unanswerable | no | A2 | answered a question with no answer |
| q013 | factoid | no | R1 | The system answer incorrectly states that overtime payments are expressly excluded from earnings, which contradicts the gold answer's definition of earnings as wages/salary (which typically includes overtime) and omits specific items like commission and special living allowances while adding unverified exclusions. |
| q021 | table_lookup | partial | ? | The system answer correctly lists the surcharge percentages but omits the condition stated in the gold answer that the penalty applies 'unless the delay was beyond its control'. |
| q031 | numeric_conditional | partial | ? | The system answer correctly states the main rule and threshold but misses the specific exceptions mentioned in the gold answer (disciplinary dismissal and employment duration less than 180 days). |
| q033 | numeric_conditional | partial | ? | The system answer correctly states the total duration of twelve weeks but omits the specific breakdown (two weeks before and ten weeks after) provided in the gold answer. |
| q034 | false_premise | no | ? | The system answer incorrectly states that the post-confinement leave is four weeks for women with two or more children, whereas the gold answer specifies that the six-week total (four weeks post-confinement) applies only when the child is not born alive, not based on the number of children. |
| q036 | numeric_conditional | partial | ? | The system answer correctly states the monthly limit but misses the weekly limit condition (total hours including overtime not exceeding 60) specified in the gold answer. |
| q052 | numeric_conditional | partial | ? | The system answer correctly identifies the 180-day threshold but omits the critical condition that the Act only excludes employment ending within the first twelve months, and fails to mention the specific inclusions (absences, strikes, etc.) in the calculation. |
| q054 | table_lookup | no | ? | The system answer incorrectly states the compensation is 20 months' salary, whereas the gold answer specifies 22.5 months' salary based on a tiered formula (2.5 months for the first 5 years and 2 months for the next 5). |
| q064 | paraphrase | no | A1 | declined a question that has an answer |
| q065 | multi_hop | no | A1 | declined a question that has an answer |
| q066 | multi_hop | partial | ? | The system answer omits the ground for cancellation at the union's request upon dissolution, which is explicitly included in the gold answer. |
| q074 | multi_hop | no | A1 | declined a question that has an answer |
| q077 | numeric_conditional | no | A1 | declined a question that has an answer |
| q091 | numeric_conditional | partial | ? | The system answer omits 'the spouse's children or an adopted child' from the list of eligible family members specified in the gold answer. |
| q093 | paraphrase | no | A1 | declined a question that has an answer |
| q094 | multi_hop | partial | ? | The system answer correctly states the eligibility, notification process, and contribution amount, but it omits the specific penalty for missing contributions (loss of interest/dividend) mentioned in the gold answer. |
| q098 | false_premise | partial | ? | The system answer correctly identifies the entitlement to one whole and one half-holiday but omits the specific condition regarding full pay (working at least 28 hours) mentioned in the gold answer. |
| q102 | false_premise | partial | ? | The system answer correctly identifies the current fine range (Rs 5,000 to Rs 10,000) but omits the imprisonment penalty and the daily continuing fine mentioned in the gold answer. |
| q114 | numeric_conditional | no | A1 | declined a question that has an answer |
| q121 | multi_hop | no | ? | The system answer incorrectly states that the sources do not give a specific examination interval for air receivers, whereas the gold answer specifies a 24-month interval (or up to 4 years for solid-drawn receivers). |
| q124 | numeric_conditional | partial | ? | The system answer correctly identifies the recipient for balances over Rs 20,000 but omits the condition regarding balances under Rs 20,000 which are paid directly to certified persons, as specified in the gold answer. |

## Run metadata

- Commit: `b151efa96984cce1400989a01da30f3967a20c9e`
- Config hash: `538773560bd9`; inputs hash: `097c7494da89`
- Dataset: `evals/datasets/golden_v1.jsonl`, version v1, SHA-256 `78d1245a7e67`
- Models: generator `openai/gpt-oss-120b`, judge `qwen/qwen3.8-27b`, small `openai/gpt-oss-20b`; embeddings `BAAI/bge-m3`
- Chunker: `structure-512-v1+ctx`; retrieval depth 50, top 8 sent to the generator
- Prompts: `src/verity_rag/generation/prompts/answer_v3.md` (02fef6385cb7), `evals/judges/judge_v1.md` (6af4347be5c5), `src/verity_rag/generation/prompts/system_v3.md` (09d225680756), `src/verity_rag/verification/prompts/verify_v1.md` (05a241e15eb4)
