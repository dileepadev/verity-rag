# Ablations

One change at a time, on the dev split of the golden set (docs/design.md §12.4). Written by `make ablations` from the reports' JSON summaries in [reports/](reports/); each report has the run's 95% intervals and metadata.

Answers: `all` dev questions, the 20-question `smoke` sample, or `none` (retrieval only, no LLM calls). Retrieval metrics always cover every dev question. Each golden set version has its own table, newest first: runs on different versions score different questions, so they can't be compared.

## Golden set v1

| Exp | Change | Answers | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Correctness | Faithfulness | Citation precision | Abstention F1 | False refusal | Tokens/query | Latency p95 | Retrieval p95 | Report |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E4 | + reranker | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.750 | n/a | n/a | 0.667 | 0.000 | 3,577 | 26.4 s | 0.4 s | [report](reports/2026-12-21-a278921-E4-smoke.md) |
| E5 | + query rewrite | none | 0.784 | 0.867 | 0.676 | 0.549 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 83.4 s | [report](reports/2026-12-21-a278921-E5-dev-retrieval.md) |
| E6-20b-high | generator gpt-oss-20b, reasoning high | smoke | 0.759 | 0.830 | 0.649 | 0.526 | 0.525 | n/a | n/a | 0.667 | 0.000 | 4,782 | 296.7 s | 279.3 s | [report](reports/2026-12-25-c2d580e-E6-20b-high-smoke.md) |
| E6-20b-low | generator gpt-oss-20b, reasoning low | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.650 | n/a | n/a | 0.857 | 0.000 | 3,348 | 133.2 s | 138.5 s | [report](reports/2026-12-21-a278921-E6-20b-low-smoke.md) |
| E6-20b-medium | generator gpt-oss-20b, reasoning medium | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.625 | n/a | n/a | 0.667 | 0.000 | 3,671 | 117.8 s | 117.7 s | [report](reports/2026-12-21-a278921-E6-20b-medium-smoke.md) |
| E7-top12 | context budget, top 12 chunks | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.675 | n/a | n/a | 0.667 | 0.000 | 5,076 | 42.6 s | 0.3 s | [report](reports/2026-12-21-a278921-E7-top12-smoke.md) |
| E7-top5 | context budget, top 5 chunks | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.700 | n/a | n/a | 0.667 | 0.000 | 2,432 | 19.7 s | 0.3 s | [report](reports/2026-12-21-a278921-E7-top5-smoke.md) |
| E8 | + context assembly, verifier (gate 1 swept) | smoke | 0.772 | 0.843 | 0.654 | 0.533 | 0.650 | n/a | n/a | 0.500 | 0.125 | 3,544 | 42.4 s | 0.3 s | [report](reports/2026-12-21-a278921-E8-smoke.md) |
| serving | Served pipeline (E8 + gate 1, small reranker on the top 20, rules in a system prompt) | smoke | 0.637 | 0.768 | 0.523 | 0.423 | 0.750 | n/a | n/a | 0.800 | 0.125 | 3,646 | 17.1 s | 6.9 s | [report](reports/2026-12-24-0e7ddbf-serving-smoke.md) |
| serving | Served pipeline (E8 + gate 1, small reranker on the top 20) | none | 0.637 | 0.768 | 0.523 | 0.423 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 3.8 s | [report](reports/2026-12-24-b4bf812-serving-dev-retrieval.md) |

Quality against cost on golden set v1, for rows with answers:

![Correctness against tokens](ablations.svg)

## Golden set v0

| Exp | Change | Answers | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Correctness | Faithfulness | Citation precision | Abstention F1 | False refusal | Tokens/query | Latency p95 | Retrieval p95 | Report |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E0 | Baseline: fixed 512-token chunks, dense only, no rerank | all | 0.534 | 0.672 | 0.492 | 0.448 | 0.629 | n/a | n/a | 0.667 | 0.107 | 4,466 | 36.1 s | n/a | [report](reports/2026-12-16-f83ad01-E0-dev.md) |
| E1 | Structure-aware chunking | none | 0.570 | 0.662 | 0.450 | 0.395 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | [report](reports/2026-12-19-2d94652-E1-dev-retrieval.md) |
| E1-clean | E1 + layout cleanup (margin notes, false tables) | none | 0.644 | 0.680 | 0.582 | 0.458 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | [report](reports/2026-12-20-daeea9d-E1-clean-dev-retrieval.md) |
| E2 | + contextual headers | none | 0.656 | 0.846 | 0.546 | 0.475 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | [report](reports/2026-12-19-2d94652-E2-dev-retrieval.md) |
| E2-clean | E2 + layout cleanup | none | 0.635 | 0.790 | 0.597 | 0.489 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | [report](reports/2026-12-20-daeea9d-E2-clean-dev-retrieval.md) |
| E3 | + keyword search + RRF (hybrid) | none | 0.662 | 0.748 | 0.446 | 0.398 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | [report](reports/2026-12-20-ea45e86-E3-dev-retrieval.md) |
| E4 | + reranker | none | 0.789 | 0.825 | 0.685 | 0.541 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 129.2 s | [report](reports/2026-12-20-053d282-E4-dev-retrieval.md) |
