# Judge calibration

Judge `qwen/qwen3.8-27b` with prompt `evals/judges/judge_v3.md`, against hand labels on 59 answers.
The answers are the sheet's `measure` half, split by question.
Target: κ ≥ 0.70 on every criterion (docs/design.md §12.3).

| Criterion | Labels | Agreement | Cohen's κ | Meets target | Judge undecided |
| --- | --- | --- | --- | --- | --- |
| correct | 59 | 83% | 0.67 | no | 0 |
| faithful | 59 | 85% | 0.62 | no | 0 |
| citation | 149 | 82% | 0.56 | no | 0 |

## correct: hand label (rows) against the judge (columns)

| Hand \ judge | yes | partial | no |
| --- | --- | --- | --- |
| yes | 34 | 0 | 1 |
| partial | 6 | 5 | 0 |
| no | 3 | 0 | 10 |

## faithful: hand label (rows) against the judge (columns)

| Hand \ judge | yes | no |
| --- | --- | --- |
| yes | 38 | 5 |
| no | 4 | 12 |

## citation: hand label (rows) against the judge (columns)

| Hand \ judge | yes | no |
| --- | --- | --- |
| yes | 92 | 18 |
| no | 9 | 30 |
