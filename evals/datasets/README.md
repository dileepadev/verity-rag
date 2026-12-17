# Evaluation datasets

Datasheet for the golden set, following "Datasheets for Datasets" ([design §12.1](../../docs/design/05-evaluation.md#121-golden-dataset)). This folder holds human-labelled data: coding agents don't edit it in a pull request ([AGENTS.md](../../AGENTS.md)). To suggest a question, open an issue with the question and its evidence as `(document, page, quote)`.

## Files

| File | What it is |
| --- | --- |
| `seed_questions.yaml` | 40 seed questions (#7): questions and categories only, no answers or evidence |
| `golden_v0.jsonl` | Golden set v0 (#12): 50 labelled questions, one JSON object per line ([design Appendix A](../../docs/design/appendices.md#appendix-a-golden-set-entries-jsonl)) |

## Motivation

The golden set measures retrieval, answers, citations and abstention for Verity RAG on Sri Lanka's labour law. v0 is written **before** any tuning, so that the E0 baseline and every later experiment are measured against the same questions.

## Composition

| | Count |
| --- | --- |
| Questions | 50 |
| Answerable (incl. false premise) | 40 |
| Unanswerable | 10 |
| dev / test | 35 / 15 |
| Evidence items | 91, on 15 of the 58 documents in the corpus |

| Category | dev | test | Total |
| --- | --- | --- | --- |
| `factoid` | 7 | 2 | 9 |
| `paraphrase` | 5 | 2 | 7 |
| `multi_hop` | 3 | 1 | 4 |
| `table_lookup` | 2 | 1 | 3 |
| `numeric_conditional` | 8 | 5 | 13 |
| `false_premise` | 3 | 1 | 4 |
| `unanswerable` | 7 | 3 | 10 |

By difficulty: 17 easy, 23 medium, 10 hard.

By source: 38 paraphrased from official FAQs (EPF Department, 18; Employees' Trust Fund Board, 10; Department of Labour, 10) and 12 synthetic.

## Collection

- **FAQ paraphrases (38):** real questions from the [EPF](https://epf.lk/?page_id=756) and [ETF](https://etfb.lk/) FAQ pages and the Department of Labour's [chatbot questions and answers](https://labourdept.gov.lk/wp-content/uploads/2025/01/faq.pdf), paraphrased so no question is copied verbatim; the URL is in `source_url`.
- **Synthetic (12):** written by a coding agent from corpus topics that no real-question source covered (#7) and reviewed by the maintainer. Capped at 30% of the set (§12.1); 24% in v0.
- **Unanswerable (10):** plausible questions the corpus has no provision for, checked by searching the parsed text; what was searched is in `notes`.

## Labelling

- Every label (answerable, category, gold answer, evidence, difficulty) follows [docs/labeling-guide.md](../../docs/labeling-guide.md).
- Evidence is `(document, page, quote)`: a source ID, a PDF page counted from 1, and a quote copied from the parsed text. `make check-golden` confirms every quote is on its page (normalized fuzzy match of at least 0.9); in v0 every quote matches exactly after normalization.
- Gold answers follow the corpus as indexed on 2026-12-16: the Labour Code compilation (ADR-010) and 13 amendment Acts from 2018 to 2022 (#62). Where an amendment changed a rule, the gold answer follows the amendment and quotes it.
- One labelling pass; no inter-annotator agreement is measured in v0.

## Splits

- dev (35) for tuning, test (15) for reporting. **Never tune on test.**
- Proposed at random within each category with a fixed seed (`evals.golden.split_seed` in `configs/default.yaml`), and kept as proposed.
- A question never changes split: v0 test questions stay in test in v1 and v2.

## Known biases and limits

- **Agent-picked seeds:** at the maintainer's request, a coding agent picked and paraphrased the 40 seed questions (#7), and the template carried over their categories; every category was checked against the corpus while labelling.
- **Pension funds over-represented:** 28 of 50 questions are about the EPF or the ETF, compared with, for example, 4 on factories and 2 on trade unions.
- **Out-of-date sources:** the Department of Labour's questions and answers predate some amendments; two questions (q045, q047) turn its outdated answers into false-premise questions.
- **Missing Acts:** the 2024 and 2025 minimum wage amendments and the Minimum Retirement Age of Workers Act are not in the corpus yet (#75), so no v0 question depends on the minimum wage amount or the retirement age.
- **English only;** no multilingual, temporal or out-of-scope questions in v0.
- **Small:** with 15 test questions, headline metrics have wide confidence intervals; report them with 95% bootstrap intervals (§12.2).

## Uses

Evaluation of this system only: retrieval metrics, answer and citation grading, abstention. Not legal advice, and not a training set.

## License

The questions and labels are this project's (MIT). Quotes are short excerpts of official texts, which have no copyright in Sri Lanka (Intellectual Property Act No. 36 of 2003, s. 8(b)); the PDFs themselves are not redistributed (ADR-010).

## Version history

| Version | Date | Change |
| --- | --- | --- |
| v0 | 2026-12-16 | 50 questions written before tuning (#12) |
