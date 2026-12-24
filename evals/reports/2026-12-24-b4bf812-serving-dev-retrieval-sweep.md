# Gate 1 threshold sweep (E8)

Run `serving-dev-retrieval-b4bf812-f3ecaabb`, replayed for 5050 (τ₁, τ₂) pairs with no new LLM calls (docs/design.md §8.7). τ₁ is the lowest best rerank score that passes; τ₂ the score enough sources must reach. The run has no answers, so gate 1 is replayed alone over every question.

![Abstention precision against recall](2026-12-24-b4bf812-serving-dev-retrieval-sweep.svg)

Candidates keep false refusals at or below 10%, best F1 first. The operating point is the maintainer's choice.

| τ₁ | τ₂ | Precision | Recall | F1 | False refusal | Declined |
| --- | --- | --- | --- | --- | --- | --- |
| 1.00 (off) | 1.00 | - | 0.00 | - | 0.00 | 0 |
| 7.60 | 1.00 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.11 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.22 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.33 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.44 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.55 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.66 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.77 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.88 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 1.99 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 2.10 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 2.21 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 2.32 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 2.43 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
| 7.60 | 2.54 | 0.65 | 0.65 | 0.65 | 0.10 | 23 |
