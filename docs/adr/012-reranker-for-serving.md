---
status: proposed
date: 2026-12-24
---

# Rerank with ettin-reranker-32m-v1 when serving

## Context and problem statement

Reranking 50 passages with `BAAI/bge-reranker-v2-m3` ([ADR-004](../design/10-decisions-and-deliverables.md#25-architecture-decision-records)) takes about 110 s a question on a laptop CPU. The API stops an LLM call after 30 s, the latency target is 8 s, and Cloud Run's free tier gives about 2 vCPU ([design §16.2](../design/06-operations-and-cost.md#162-latency-budget-target-warm-instance)). Which reranker should the API use?

The scores do two jobs: they order the passages, and gate 1 declines a question when they are low ([design §8.7](../design/03-components.md#87-verification-and-abstention-three-gates)).

## Considered options

All were scored on the same 50 candidates for each of the 105 dev questions of golden set v1. Retrieval is measured on the 82 with evidence; 8 passages are sent to the generator. Gate 1 is replayed alone with every observed score as a threshold, at its best F1 with false refusals at or below 10%. (`make sweep` uses a grid, so its F1 is slightly lower.) Times are on 2 threads of an i7-8550U.

| Reranker | Depth | Recall@8 | Recall@10 | MRR@10 | Gate 1 F1 | Seconds a question |
| --- | --- | --- | --- | --- | --- | --- |
| None | 0 | 0.697 | 0.725 | 0.519 | no scores | 0 |
| `bge-reranker-v2-m3` | 50 | 0.816 | 0.843 | 0.654 | 0.73 | 270 |
| `bge-reranker-v2-m3` | 20 | 0.788 | 0.802 | 0.633 | 0.73 | 108 |
| `bge-reranker-v2-m3` | 10 | 0.701 | 0.725 | 0.598 | 0.70 | 54 |
| `bge-reranker-v2-m3`, 8-bit, cut to 256 | 20 | 0.681 | 0.733 | 0.452 | 0.59 | not timed alone |
| `bge-reranker-base`, 8-bit | 20 | 0.733 | 0.794 | 0.499 | 0.61 | 10 |
| `gte-reranker-modernbert-base`, 8-bit | 20 | 0.727 | 0.773 | 0.485 | 0.58 | 14 |
| **`ettin-reranker-32m-v1`** | **20** | **0.727** | **0.768** | **0.523** | **0.68** | **3** |
| `ettin-reranker-32m-v1` | 50 | 0.716 | 0.778 | 0.510 | 0.65 | 8 |
| `ettin-reranker-32m-v1`, 8-bit | 20 | 0.642 | 0.670 | 0.433 | 0.52 | 2 |
| `ms-marco-MiniLM-L6-v2` | 50 | 0.619 | 0.697 | 0.475 | 0.46 | 9 |

"Cut to 256" shortens each passage to 256 tokens. 8-bit weights make a model faster on CPU and shift its scores slightly.

## Decision outcome

Chosen option: "`cross-encoder/ettin-reranker-32m-v1` on the top 20", because it is the only one near the latency target, and none of the other options that fit the 30 s limit is clearly better at both jobs. Full precision is used because 8-bit weights made this model worse than no reranker.

This is a trade for speed, not a quality gain. Against `bge-reranker-v2-m3` at depth 50, the 8 passages sent hold less of the evidence (0.727 against 0.816), and gate 1 is a little weaker. `bge-reranker-v2-m3` in 8 bits at depth 10 would take about 19 s; its quality in 8 bits wasn't measured.

The setting is in `configs/experiments/serving.yaml`. The experiments keep `bge-reranker-v2-m3` at depth 50, so earlier runs stay comparable.

### Consequences

- Good, because reranking takes seconds instead of minutes, and the model has 32 million parameters instead of 568 million, so the instance starts faster and needs less memory.
- Bad, because the most relevant passage comes first less often than with `bge-reranker-v2-m3`: MRR@10 is about that of having no reranker. All 8 passages are sent either way, so the generator still sees the evidence.
- Bad, because the model reads English only. The corpus and the golden set are in English; another language needs another reranker.
- Its scores aren't between 0 and 1, so gate 1's thresholds are on its own scale. Changing the model or the depth needs a new sweep.
- To revisit: a GPU or a hosted reranker would allow the larger model, and both cost money ([design §17](../design/06-operations-and-cost.md#17-cost-model)). Faster CPU runtimes (ONNX, OpenVINO) weren't tried.

## More information

Issue #112. The [error analysis](../error-analysis.md#reranker-for-serving-112-2026-12-24) has the gate 1 sweep and the limits of this comparison.
