# Judge calibration

Judge `qwen/qwen3.8-27b` with prompt `evals/judges/judge_v2.md`, against hand labels on 100 answers.
Target: κ ≥ 0.70 on every criterion (docs/design.md §12.3).

| Criterion | Labels | Agreement | Cohen's κ | Meets target | Judge undecided |
| --- | --- | --- | --- | --- | --- |
| correct | 100 | 79% | 0.65 | no | 0 |
| faithful | 100 | 89% | 0.68 | no | 0 |
| citation | 256 | 80% | 0.40 | no | 0 |

## correct: hand label (rows) against the judge (columns)

| Hand \ judge | yes | partial | no |
| --- | --- | --- | --- |
| yes | 48 | 14 | 0 |
| partial | 1 | 12 | 3 |
| no | 0 | 3 | 19 |

## faithful: hand label (rows) against the judge (columns)

| Hand \ judge | yes | no |
| --- | --- | --- |
| yes | 73 | 1 |
| no | 10 | 16 |

## citation: hand label (rows) against the judge (columns)

| Hand \ judge | yes | no |
| --- | --- | --- |
| yes | 181 | 7 |
| no | 43 | 25 |
