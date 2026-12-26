# Evaluation datasets

Datasheet for the golden set, following "Datasheets for Datasets" ([design §12.1](../../docs/design/05-evaluation.md#121-golden-dataset)). This folder holds human-labelled data: coding agents don't edit it in a pull request ([AGENTS.md](../../AGENTS.md)). To suggest a question, open an issue with the question and its evidence as `(document, page, quote)`.

## Files

| File | What it is |
| --- | --- |
| `seed_questions.yaml` | 40 seed questions (#7): questions and categories only, no answers or evidence |
| `golden_v0.jsonl` | Golden set v0 (#12): 50 labelled questions, one JSON object per line ([design Appendix A](../../docs/design/appendices.md#appendix-a-golden-set-entries-jsonl)). Kept unchanged, so the v0 reports can be reproduced. |
| `golden_v1.jsonl` | Golden set v1 (#20): the 50 v0 questions with the same IDs, labels and splits, plus 100 new ones (q051 to q150). Kept unchanged, like v0. |
| `golden_v2.jsonl` | Golden set v2 (#107): the 150 v1 questions with the same IDs, labels and splits, plus 15 new ones (q151 to q165). The set in use (`evals.golden.path`). |

## Motivation

The golden set measures retrieval, answers, citations and abstention for Verity RAG on Sri Lanka's labour law. v0 is written **before** any tuning, so that the E0 baseline and every later experiment are measured against the same questions. v1 triples the set while retrieval and generation are tuned, covers every category except temporal and multilingual, and adds questions that should be declined. v2 adds questions on the Acts of 2021, 2024 and 2025 that joined the corpus after v1: the national minimum wage, the minimum retirement age and women's night work in outsourcing companies.

## Composition

Golden set v2:

| | Count |
| --- | --- |
| Questions | 165 (50 from v0, 100 from v1, 15 new) |
| Answerable (incl. false premise) | 131 |
| Unanswerable | 30 |
| Out of scope | 4 |
| dev / test | 120 / 45 |
| Evidence items | 279, on 30 of the 64 documents in the corpus |

| Category | dev | test | Total | New in v2 |
| --- | --- | --- | --- | --- |
| `factoid` | 21 | 7 | 28 | 2 |
| `paraphrase` | 16 | 6 | 22 | 3 |
| `multi_hop` | 20 | 6 | 26 | 5 |
| `table_lookup` | 7 | 3 | 10 | 1 |
| `numeric_conditional` | 22 | 10 | 32 | 2 |
| `false_premise` | 10 | 3 | 13 | 1 |
| `unanswerable` | 21 | 9 | 30 | 1 |
| `out_of_scope` | 3 | 1 | 4 | 0 |

Unanswerable and false-premise questions make up 43 of 165 (26%), above the 25% that §12.1 asks for; with the out-of-scope questions, 47 of 165 should be declined or corrected.

By difficulty: 51 easy, 88 medium, 26 hard.

By source: 116 paraphrased from FAQ pages (Department of Labour, 59; EPF Department, 29; Employees' Trust Fund Board, 18; Sri Lankan payroll and HR sites, 10) and 49 synthetic.

v1 alone: 150 questions, 117 answerable, 29 unanswerable and 4 out of scope, 105 dev and 45 test, 250 evidence items on 25 documents.

v0 alone: 50 questions, 40 answerable and 10 unanswerable, 35 dev and 15 test, 91 evidence items on 15 documents.

## Collection

- **Official FAQ paraphrases (106):** real questions from the [EPF](https://epf.lk/?page_id=756) members' and [employers'](https://epf.lk/?page_id=811) FAQ pages, the [ETF](https://etfb.lk/) employers' and benefits FAQ pages and the Department of Labour's [chatbot questions and answers](https://labourdept.gov.lk/wp-content/uploads/2025/01/faq.pdf), paraphrased so no question is copied verbatim; the URL is in `source_url` and the FAQ question in `notes`.
- **FAQ paraphrases from other sites (10, new in v2):** no official FAQ covers the minimum wage or the retirement age, so these paraphrase questions from the FAQ sections of four Sri Lankan payroll and HR sites. Only the question comes from the site; the gold answer and evidence come from the Acts.
- **Synthetic (49):** the 12 v0 questions written by a coding agent from corpus topics that no real-question source covered (#7) and reviewed by the maintainer, 32 v1 questions written the same way from provisions the FAQs don't ask about (workmen's compensation schedules, shop and office holidays, trainees, mines, Wages Boards), and 5 v2 questions written the same way from the new Acts. Capped at 30% of the set (§12.1); 29% in v1, 30% in v2 (49 of 165).
- **Unanswerable (30):** plausible questions the corpus has no provision for, checked by searching the parsed text; what was searched is in `notes`. In v1, 13 of the 19 new ones paraphrase real FAQ questions about administrative services the law doesn't cover (online payments, cheque details, welfare schemes, contact offices).
- **Out of scope (4):** questions that aren't about labour law, including one that asks the system to ignore its instructions. Like unanswerable questions, they have no gold answer or evidence, and the only correct reply is to decline.

## Labelling

- Every label (answerable, category, gold answer, evidence, difficulty) follows [docs/labeling-guide.md](../../docs/labeling-guide.md).
- Evidence is `(document, page, quote)`: a source ID, a PDF page counted from 1, and a quote copied from the parsed text. `make check-golden` confirms every quote is on its page (normalized fuzzy match of at least 0.9); in v0 every quote matches exactly after normalization, and in v1 and v2 every quote scores at least 0.99.
- Gold answers follow the corpus as indexed on 2026-12-16 for v0 and 2026-12-19 for v1: the Labour Code compilation (ADR-010) and 13 amendment Acts from 2018 to 2022 (#62). The new v2 answers follow it as indexed on 2026-12-26, with the six Acts of #75 and #107. Where an amendment changed a rule, the gold answer follows the amendment and quotes it.
- One labelling pass; no inter-annotator agreement is measured. The judge's agreement with human grades is measured separately, in [evals/judges/calibration/](../judges/calibration/).

## Splits

- dev (120) for tuning, test (45) for reporting. **Never tune on test.**
- Proposed at random within each category with a fixed seed (`evals.golden.split_seed` in `configs/default.yaml`), and kept as proposed. The v1 questions were split on their own (30 of 100 in test), so the v0 splits didn't move.
- The 15 v2 questions are all in dev (#107). The test split is the same 45 questions as in v1, so test results before and after v2 compare directly. It holds no question on the new Acts.
- A question never changes split: v0 test questions stay in test in v1 and v2.

## Known biases and limits

- **Agent-picked seeds:** at the maintainer's request, a coding agent picked and paraphrased the 40 seed questions (#7), and the template carried over their categories; every category was checked against the corpus while labelling.
- **Pension funds over-represented:** 54 of 150 questions are about the EPF or the ETF, because their FAQ pages are the richest real-question source. v1 adds factories (10 questions cite the Factories Ordinance or its 2021 amendment) and trade unions (9 cite the Trade Unions Ordinance or its regulations).
- **Out-of-date sources:** the Department of Labour's questions and answers predate some amendments; two questions (q045, q047) turn its outdated answers into false-premise questions. Where an FAQ answer and the corpus disagree, the gold answer follows the corpus and `notes` says so (q125: the EPF FAQ leaves incentive payments out of earnings; the return form counts them in).
- **Older labels and newer Acts:** the v0 and v1 labels were written before the six Acts of #75 and #107 were in the corpus. One is affected: q046 (test) gives 8 p.m. as the latest hour for women in shops and offices, which since Act No. 28 of 2024 no longer holds in IT and outsourcing companies. Its label is kept, because a test label isn't changed after results have been measured on it; q165 covers the exception.
- **English only;** no multilingual or temporal questions, and only 4 out-of-scope ones.
- **Few FAQ questions on some laws:** no real-question source asks about workmen's compensation, gratuity, shop and office holidays or mines, so those questions are synthetic.
- **Small:** with 45 test questions, headline metrics still have wide confidence intervals; report them with 95% bootstrap intervals (§12.2).

## Uses

Evaluation of this system only: retrieval metrics, answer and citation grading, abstention. Not legal advice, and not a training set.

## License

The questions and labels are this project's (MIT). Quotes are short excerpts of official texts, which have no copyright in Sri Lanka (Intellectual Property Act No. 36 of 2003, s. 8(b)); the PDFs themselves are not redistributed (ADR-010).

## Version history

| Version | Date | Change |
| --- | --- | --- |
| v0 | 2026-12-16 | 50 questions written before tuning (#12) |
| v1 | 2026-12-19 | 100 new questions (q051 to q150), out-of-scope questions, splits of v0 unchanged (#20) |
| v2 | 2026-12-26 | 15 new questions (q151 to q165) on the minimum wage, the minimum retirement age and night work, all in dev; the test split is unchanged (#107) |
