# Ablations

One change at a time, on the dev split of the golden set (docs/design.md §12.4). Written by `make ablations` from the reports' JSON summaries in [reports/](reports/); each report has the run's 95% intervals and metadata.

Answers: `all` dev questions, the 20-question `smoke` sample, or `none` (retrieval only, no LLM calls). Retrieval metrics always cover every dev question. Each golden set version has its own table, newest first: runs on different versions score different questions, so they can't be compared.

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
