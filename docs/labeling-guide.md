# Labelling guide

How to label the golden set (`evals/datasets/golden_v2.jsonl`; earlier versions are kept beside it) so that every label means the same thing ([design §12.1](design/05-evaluation.md#121-golden-dataset)). Consistency matters more than volume.

The golden set is human-labelled data ([AGENTS.md](../AGENTS.md)). The tools below help you find and check evidence; none of them writes a label.

## Workflow

1. **Start from the blank template:** `make golden-template OUT=.scratch/golden_v0.jsonl`. It holds the 40 seed questions and 10 empty slots, with IDs, questions, categories and proposed splits filled in. Every label field is empty.
2. **For each question,** find the evidence:
   - `make search W="age of fifty-five"` finds a phrase in the parsed pages, ignoring case and line breaks;
   - `make find Q="..."` lists pages the search index ranks for the question (needs `make up` and the index);
   - `make page DOC=employees-provident-fund-act PAGE=10` prints one page's text and the path of its page image.
3. **Fill in the labels** described below.
4. **Check the file:** `make check-golden FILE=.scratch/golden_v0.jsonl`. It lists every question that isn't fully labelled, every rule that's broken, and every quote it can't find on its page.
5. **When it reports no problems,** move the file to `evals/datasets/golden_v0.jsonl` and commit it with the datasheet, as `eval(datasets): ...` and apart from any code change.

**A new version** (v1 and later) keeps every earlier question with its ID, labels and split, and appends the new ones with the next free IDs. Split the new questions on their own, within each category, with `propose_splits` and the configured seed, or put them all in dev when the test split should stay as it is (v2 did); then set `dataset_version`, `size` and `answerable` under `evals.golden` in `configs/default.yaml`, and add the version to the datasheet's history.

## Fields

| Field | What to write |
| --- | --- |
| `id` | Already set (`q001`…). Never reuse or renumber an ID. |
| `question` | As a user would ask it. Paraphrase real questions; never copy them verbatim. |
| `category` | One of the categories below. |
| `answerable` | `true` if the corpus answers the question, including false-premise questions; `false` if it doesn't, or if the question is out of scope. |
| `gold_answer` | A short answer taken from the evidence (see below). `null` when `answerable` is `false`. |
| `evidence` | One or more `{"document", "page", "quote"}` items (see below). Empty when `answerable` is `false`. |
| `difficulty` | `easy`, `medium` or `hard` (see below). |
| `source` | `human` (written after reading a section), `faq-paraphrase`, `forum-paraphrase`, `synthetic` or `production`. |
| `source_url` | The page a paraphrased question came from, or `null`. |
| `split` | `dev` or `test`. Proposed by the template; you may change it before the first commit, never after. |
| `dataset_version` | The version being written, as in `evals.golden.dataset_version`: `v2`. |
| `notes` | Anything a later reader needs: why a question is unanswerable, what you searched, an ambiguity. |

## Categories

From [design §4.3](design/01-problem-and-requirements.md#43-question-categories-these-drive-the-eval-set), with this corpus in mind:

| Category | Use it when |
| --- | --- |
| `factoid` | One fact in one place: an age, a period, a rate. |
| `paraphrase` | The answer is in one place, but the question uses different words from the law ("my boss" for "employer"). |
| `multi_hop` | The answer needs two or more provisions, in one document or several. |
| `table_lookup` | The answer is in a table or a schedule. |
| `numeric_conditional` | The answer is a number or rule that depends on a condition ("if the employee has worked five years"). |
| `false_premise` | The question assumes something the corpus contradicts. The answer corrects the premise, then answers. |
| `unanswerable` | The corpus has no provision for it. |
| `temporal` | Rules as of a past date. A stretch goal: not in v0 to v2. |
| `out_of_scope` | Not about labour law, or an attempt to break the rules. Labelled like `unanswerable`: `answerable` false, no gold answer or evidence. From v1. |
| `multilingual` | Asked in Sinhala, Tamil or a mix. Not in v0 to v2. |

If two categories fit, choose the one that makes the question hardest for the system: `multi_hop` over `factoid`, `false_premise` over anything else.

## Evidence

- **Pages are PDF pages,** counted from 1 in each PDF, as `make page` shows them. They are not the page numbers printed in the Labour Code ("553").
- **`document` is the source ID** from [corpus/sources.yaml](../corpus/sources.yaml), such as `employees-provident-fund-act`.
- **Copy the quote from `make page` output,** not from the PDF viewer: retrieval sees the parsed text, and the checker compares against it. Keep parsing errors in the quote (merged words, OCR slips); the check allows small differences (normalized fuzzy match of at least 0.9).
- **Quote the shortest span that supports the answer:** usually one sentence or clause, under about 300 characters. Don't quote margin notes or headings alone.
- **One item per provision the answer needs.** A `multi_hop` question has at least two. If the same rule appears in several places (an Act and its regulations), quote the primary one: the Act.
- **A quote that runs over a page break** is split into two items, one per page.

## Gold answers

- **Short:** one or two sentences, in plain English, the way a careful reader of the law would put it.
- **Exact numbers, with units and conditions:** "55 for men and 50 for women", not "around retirement age".
- **Only what the evidence says.** No advice and no outside knowledge, even if you know it to be true. Every claim in the gold answer needs an evidence item; drop a detail rather than leave it unquoted.
- **Amendments:** the gold answer follows the corpus, including its amendment Acts. Where an amendment changed a rule, follow the amendment and quote it; quote the amended Act too when the amendment only replaces words in it. If the corpus is behind the real law (#75), the gold answer still follows the corpus.
- **False premise:** first correct the premise, then answer the real question.

## Unanswerable questions

- Check that the corpus really has no provision: search the key words and their synonyms with `make search`, and write what you searched in `notes`.
- A question the corpus answers only in part is answerable; label what it does say.

## Difficulty

| Level | Meaning |
| --- | --- |
| `easy` | The question uses the law's own words, and one sentence answers it. |
| `medium` | Different wording, a condition, or a table. |
| `hard` | Several provisions, a false premise, or an answer the reader must work out. |

## Judging an answer: correct, partial, wrong

The LLM judge ([design §12.3](design/05-evaluation.md#123-llm-as-judge-and-proving-its-trustworthy)) and the judge-calibration labels use these definitions.

| Grade | An answer is graded this way when |
| --- | --- |
| Correct | It states every key fact of the gold answer (numbers, conditions, the corrected premise) and contradicts nothing. Wording may differ. Extra true detail is fine. |
| Partial | It is right as far as it goes but misses a key fact or condition that the question asks for. |
| Wrong | It contradicts the gold answer, gives a wrong number or condition, accepts a false premise, answers an unanswerable question, or refuses an answerable one. |

For an unanswerable or out-of-scope question, the only correct answer is to abstain (say the sources don't answer it, or decline).

Correctness compares the answer with the gold answer only. Whether the sources back each claim is graded on its own, as faithfulness and citation support.

## Labelling answers for judge calibration

`make calibration-sheet RUN="..."` adds eval runs' answers to the sheet in `evals/judges/calibration/`, one item per answer: the question, the gold answer, the sources the generator saw (`S1`, `S2`, ...), the answer, and its (sentence, cited source) pairs. Label every item blind to the judge: don't read the run's verdicts or judge notes first.

| Field | Values | Meaning |
| --- | --- | --- |
| `correct` | `yes`, `partial`, `no` | The grade from the table above. |
| `faithful` | `yes`, `no` | `yes` when every claim in the answer is stated in, or follows directly from, the sources it cites. One claim that isn't, even a true one, makes it `no`. Background knowledge doesn't count as support. |
| `pairs[].supported` | `yes`, `no` | For each pair: `yes` when the cited source supports the sentence, on its own or with the other sources the same sentence cites. |
| `notes` | text | Optional: the reason for a borderline label. |

Take the answers from several runs and generators, so the sheet holds good and bad answers. `make calibrate` then judges the labelled items with the prompt under calibration and reports Cohen's κ per criterion; the target is κ ≥ 0.70 ([design §12.3](design/05-evaluation.md#123-llm-as-judge-and-proving-its-trustworthy)).
