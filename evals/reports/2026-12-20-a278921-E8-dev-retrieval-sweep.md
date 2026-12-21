# Gate 1 threshold sweep (E8)

Run `E8-dev-retrieval-a278921-0dde017d`, replayed for 5050 (τ₁, τ₂) pairs with no new LLM calls (docs/design.md §8.7). τ₁ is the lowest best rerank score that passes; τ₂ the score enough sources must reach. The run has no answers, so gate 1 is replayed alone over every question.

![Abstention precision against recall](2026-12-20-a278921-E8-dev-retrieval-sweep.svg)

Candidates keep false refusals at or below 10%, best F1 first. The operating point is the maintainer's choice.

| τ₁ | τ₂ | Precision | Recall | F1 | False refusal | Declined |
| --- | --- | --- | --- | --- | --- | --- |
| 0.00 (off) | 0.00 | - | 0.00 | - | 0.00 | 0 |
| 0.03 | 0.03 | 0.73 | 0.70 | 0.71 | 0.07 | 22 |
| 0.04 | 0.03 | 0.73 | 0.70 | 0.71 | 0.07 | 22 |
| 0.05 | 0.03 | 0.70 | 0.70 | 0.70 | 0.09 | 23 |
| 0.06 | 0.00 | 0.70 | 0.70 | 0.70 | 0.09 | 23 |
| 0.06 | 0.01 | 0.70 | 0.70 | 0.70 | 0.09 | 23 |
| 0.06 | 0.02 | 0.70 | 0.70 | 0.70 | 0.09 | 23 |
| 0.02 | 0.02 | 0.78 | 0.61 | 0.68 | 0.05 | 18 |
| 0.05 | 0.00 | 0.71 | 0.65 | 0.68 | 0.07 | 21 |
| 0.05 | 0.01 | 0.71 | 0.65 | 0.68 | 0.07 | 21 |
| 0.05 | 0.02 | 0.71 | 0.65 | 0.68 | 0.07 | 21 |
| 0.04 | 0.04 | 0.67 | 0.70 | 0.68 | 0.10 | 24 |
| 0.05 | 0.04 | 0.67 | 0.70 | 0.68 | 0.10 | 24 |
| 0.06 | 0.03 | 0.67 | 0.70 | 0.68 | 0.10 | 24 |
| 0.03 | 0.02 | 0.74 | 0.61 | 0.67 | 0.06 | 19 |
| 0.04 | 0.02 | 0.74 | 0.61 | 0.67 | 0.06 | 19 |
