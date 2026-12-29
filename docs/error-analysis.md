# Error analysis

Failures found in each major run, tagged with the categories in [design §12.6](design/05-evaluation.md#126-error-analysis), with counts kept across runs. The first entry is the parsing spot-check from #10, which came before any eval run. Only the dev split is analysed; the test split is never used for tuning. Every one of its findings is category P1 (parsing error).

## Runs

| Run | Date | What was checked | Main finding |
| --- | --- | --- | --- |
| Parsing spot-check (#10) | 2026-12-15 | 30 pages against their page images | No body text lost; margin notes and false tables are the main P1 problems |
| E0 baseline, dev split (#13) | 2026-12-16 | The 15 failed questions of the 35 dev questions in golden set v0 | 8 of 15 failures come from ranking: the evidence was retrieved but ranked below the 8 chunks sent to the generator |
| E0 baseline, test split (#13) | 2026-12-16 | Run once on the 15 test questions for the `v0.1.0` release | Not analysed: the test split is never used for tuning |
| Layout cleanup (#69) | 2026-12-20 | The five spot-check pages, the corpus, and retrieval on the 35 dev questions of golden set v0 with the cleanup off and on | False tables become text and their evidence ranks higher; with contextual headers, Recall@10 is 0.790 with the cleanup against 0.846 without, and MRR@10 0.597 against 0.546 |
| Gate 1 operating point (#21) | 2026-12-21 | Gate 1 replayed alone on retrieval for the 105 dev questions of golden set v1 | τ₁ = τ₂ = 0.03 declines 16 of the 23 questions without an answer and 6 of the 82 with one (false refusals 7.3%) |
| E8 full pipeline, smoke (#23) | 2026-12-21 | The 8 failed answers of the 20 smoke questions in golden set v1 | 2 answers cut off at the token limit; the verifier declined 2 answerable questions, both times blocking a wrong draft; gate 1 at τ₁ = τ₂ = 0.03 would have declined 1 of the 2 unanswered-question failures |
| Ablations E4 to E7 (#22) | 2026-12-22 | Generator swap and context budget on the 20 smoke questions, query rewrite on retrieval for the 105 dev questions, all on golden set v1 | No change beats the default within its interval; at high reasoning effort `gpt-oss-20b` hits the output token limit on 17 of 20 answers |
| Judge calibration (#20) | 2026-12-23 | Judge v2 against the calibration labels on 100 answers from six runs | κ is below the 0.70 target on all three criteria: correctness 0.65, faithfulness 0.68, citation support 0.40. The judge is stricter than the labels on correctness and more lenient on support, so runs keep judge v1 |
| E8-gate1 full pipeline, test split (#23) | 2026-12-23 | Run once on the 45 test questions of golden set v1 for the `v0.5.0` release | Not analysed: the test split is never used for tuning |
| Reranker for serving (#112) | 2026-12-24 | Five rerankers on the same 50 candidates for the 105 dev questions of golden set v1, and gate 1 swept for the chosen one | A 32M-parameter reranker takes 3.8 s a question at p95 instead of about 110 s, and sends the generator less of the evidence: 0.727 against 0.816 |
| Served pipeline, smoke (#106) | 2026-12-24 | The 6 failed answers of the 20 smoke questions in golden set v1 | Correctness 0.750 against E8's 0.650, with intervals that overlap; no answer is cut off, but none needed more than 667 output tokens, so the run doesn't test the higher limit; 4 of the 6 failures come from search or gate 1 |
| Judge v3 calibration (#110) | 2026-12-25 | Judge v3 and v2 against the calibration labels on the 59 answers v3 wasn't drafted from | v3 misses the 0.70 target on all three criteria: correctness 0.67, faithfulness 0.62, citation support 0.56. No difference from v2 is distinguishable from chance, so runs keep judge v1 |
| Judge v3, majority of 3 runs (#110) | 2026-12-26 | Judge v3 asked again on the 16 borderline of the same 59 answers, after two labels were corrected | No verdict changed between runs, so the majority equals one run: correctness 0.67, faithfulness 0.62, citation support 0.60. All miss the 0.70 target, and runs keep judge v1 |
| Served pipeline, test split (#31) | 2026-12-25 | Run once on the 45 test questions of golden set v1 | Not analysed: the test split is never used for tuning. Correctness is 0.133 lower than `v0.5.0`'s on the same questions (95% interval 0.022 to 0.256) |
| Higher output limit (#106) | 2026-12-27 | E8, and `gpt-oss-20b` at high reasoning effort, on the 20 smoke questions of golden set v1, with 4,096 output tokens instead of 1,024 | E8: 1 cut-off instead of 2, and correctness 0.675 against 0.650. High effort: 5 cut-offs instead of 17, and 0.525 against 0.125, still no better than medium effort (0.625) |
| Served pipeline, final test run (#31) | 2026-12-27 | Run once more on the 45 test questions, unchanged in golden set v2, with the two Acts of 2024 in the index | Not analysed. Correctness is 0.589 against 0.600 two days earlier (paired difference -0.011, 95% interval -0.067 to 0.044) and 0.144 below `v0.5.0`'s (0.033 to 0.256); abstention recall falls from 0.900 to 0.800, one question of ten, and misses its target. 29 of 32 generated answers came from the LLM cache, so its latency isn't reported |
| Fixed or agentic retrieval (#33, #146) | 2026-12-29 | Agentic search, and a router between the two, against the fixed pipeline on 20 dev questions of golden set v2, 10 of them multi-hop | Agentic search uses about five times the tokens and answers no better, not even on multi-hop questions; the live app keeps the fixed pipeline |
| Retrieval changes, question by question (#37) | 2026-12-26 | Paired differences between the retrieval runs of E0 to E5 and the served pipeline | Contextual headers and the large reranker raise Recall@10 and MRR@10 by more than chance; keyword search alone lowers Recall@10; structure-aware chunks and query rewriting show no measurable effect |

## Parsing spot-check (#10), 2026-12-15

Checked by the coding agent, for the maintainer to review. Parser: Docling 2.159.0, docling-core 2.110.0, Tesseract 5.5.0 (`eng`), normalized format version 2, settings from `configs/default.yaml`.

### Method

- **Sample:** 30 of the 665 pages, chosen with random seed 10. First 10 of the 74 OCR pages (pages with no text layer), then 20 pages from the whole corpus. Two of the 20 were also OCR pages, so 12 OCR pages and 18 text-layer pages in all.
- **Check:** each page image, rendered from the PDF, was read side by side with the items in `normalized.json`: text, order, list markers, type labels, section path and tables. Typos that are in the original PDF were not counted.
- **Corpus counts:** the patterns found in the sample were then counted across all 45 documents with short scripts.

### Summary

| Problem | Pages in the sample (of 30) | Across the corpus | Effect |
| --- | --- | --- | --- |
| Body text lost | 0 | not counted | none found |
| List markers lost ("9.", "(2)") | found on the first OCR pages | 1,072 list items | **fixed** during the spot-check, see below |
| Margin notes moved or merged | 15 | not counted | section titles and amendment citations sit away from their sections, or inside body text |
| False table (body text as a 2-column table) | 3 | 64 of 157 tables, in 21 documents (rough rule) | body text split into table cells |
| Real table with wrong rows | 1 | not counted | row content shifted by one row |
| Heading levels flat | all pages with headings | 871 of 871 headings at level 1 | `section_path` is the title plus the last heading only; "PART III" is lost |
| OCR character errors | 10 of 12 OCR pages | 74 OCR pages | mostly merged words; a few change meaning |
| Small-capital headings garbled by OCR | 4 of 12 OCR pages, and 2 more that inherit a garbled title | not counted | wrong heading text in `section_path` |
| Reading-order errors | 3 | not counted | a line moved into the wrong item |
| Wrong item type | 3 | not counted | signer name as heading, citation as list item |
| Text not visible on the page | 1 | not counted | a running title and page number from the text layer |

Four pages had no problem other than flat heading levels: shop-and-office-employees-regulations p6, employees-councils-rules p5 (two text columns, read in the right order), employees-trust-fund-regulations p14 and employees-provident-fund-regulations p4.

### Findings

**List markers lost (fixed).** Docling keeps a list item's number ("9.", "(2)") in a separate `marker` field, and the first normalizer copied only the text. 1,072 list items lost their section or subsection number, which citations and questions depend on. The normalizer now writes the marker before the text, a unit test covers it, the normalized format went from version 1 to 2, and the corpus was re-parsed. The markers were checked again on the re-parsed pages.

**Margin notes.** These Acts print section titles ("Power to invest any moneys of the Fund.") and amendment citations ("[§ 15,62 of 1957.]") in the left margin. Docling keeps their text, but:

- on most pages they come out as separate items grouped before the body, under the previous page's section path;
- on some pages a margin note is merged into the end of a body item, sometimes split in two ("Workers Welfare" in one item, "Fund." in another);
- 20 of the 32 items that run across two pages picked up a margin note from the second page.

The section titles are useful for retrieval, so they should be reattached to their section, not dropped.

**False tables.** On pages with margin notes, Docling's layout model sometimes treats the whole page as a 2-column table: margin notes in column 1, body text in column 2. All the text is kept, but rows don't match subsections. Confirmed on employees-councils-act p5, industrial-disputes-act p21 and workmens-compensation-ordinance p16. A rough rule (2 columns, column 2 at least four times longer than column 1, one cell over 150 characters) flags 64 of the 157 tables. The two real tables in the sample are not flagged, but the other flagged tables were not all checked by eye.

**Real tables.** The form table on factories-regulations p13 keeps all its text, but from row 6 the row boundaries drift, so row numbers no longer match their content. The table on medical-wants-ordinance p16 keeps its columns; its row labels share one cell because the original prints them that way.

**Heading levels.** Docling gives every heading level 1, so the section path is the document title plus the last heading. "PART V" and its title "WORKERS WELFARE FUND" become two separate headings and the part number is lost. Rebuilding Part, Chapter and section levels belongs to structure-aware chunking (#17).

**OCR.** Body text on the 12 OCR pages is accurate. Most errors are merged words ("ina", "Ifthe", "asurveyor"). The ones that change meaning:

- "Part IT" and "Part ITI" for "Part II" and "Part III" in cross-references;
- "§" read as "$", "(a)" as "(@";
- on shop-and-office-employees-regulations p11, the markers (i), (ii), (iii) were read as "@)", "i)", "(ii)", so two items carry the wrong number;
- "†" read as "t", and form dot leaders read as letters.

Small-capital headings OCR badly ("HourRS", "NiGHT WorK", "Tue SHop"), and the shop-and-office-employees-act title carries "HourRS ... Orrices" into the section path of every page after it.

**Reading order and item types.** On factories-regulations p35 the date line "Colombo, 1st December, 1965." was placed inside regulation 4, and the signer's name was labelled a heading. A citation was labelled a list item on industrial-disputes-act p23 and workmens-compensation-ordinance p16.

### Pages checked

| Page | OCR | Result |
| --- | --- | --- |
| shop-and-office-employees-act p3 | yes | OCR errors; margin notes moved; a phrase split from its sentence |
| shop-and-office-employees-act p9 | yes | margin notes grouped; a lost list marker (fixed) |
| shop-and-office-employees-act p18 | yes | "Part IT"; small-capital heading garbled; margin note merged |
| employment-of-women-young-persons-children-act p2 | yes | small-capital heading garbled; merged words; margin notes grouped |
| employment-of-women-young-persons-children-act p5 | yes | merged words; "PART III" lost from the path |
| shop-and-office-employees-regulations p6 | yes | clean |
| shop-and-office-employees-regulations p11 | yes | roman-numeral markers misread and shifted; merged words |
| shop-and-office-employees-regulations p13 | yes | a stray "." marker; merged word |
| shop-and-office-employees-regulations p14 | yes | dot leaders and "†" misread; small capitals garbled |
| shop-and-office-employees-regulations p25 | yes | small-capital title garbled; date line moved |
| employees-councils-act p5 | no | false table |
| employees-councils-rules p5 | no | clean; two text columns read in order |
| employees-provident-fund-regulations p4 | no | clean; one margin citation kept before the body |
| employees-trust-fund-regulations p14 | no | clean |
| estate-labour-indian-ordinance p8 | no | margin notes grouped |
| factories-ordinance p68 | no | margin note grouped |
| factories-regulations p13 | no | real table, rows drift |
| factories-regulations p35 | no | reading-order error; signer as heading |
| foreign-employment-bureau-act p12 | no | margin notes grouped, one split and merged |
| indian-immigrant-labour-ordinance p7 | no | margin notes grouped |
| industrial-disputes-act p15 | no | margin notes grouped |
| industrial-disputes-act p21 | no | false table |
| industrial-disputes-act p23 | no | margin notes merged; citation as list item |
| industrial-disputes-orders p9 | no | two columns read in order; a margin note merged |
| medical-wants-ordinance p16 | no | form; field numbers split from fields |
| mines-female-labour-ordinance p1 | no | text not visible on the page |
| shop-and-office-employees-act p2 | yes | accurate; margin notes grouped; garbled title in the path |
| shop-and-office-employees-regulations p9 | yes | "Part ITI"; merged word |
| trade-unions-ordinance p10 | no | margin notes grouped |
| workmens-compensation-ordinance p16 | no | false table; citation as list item |

### Decisions

The maintainer decided on 2026-12-16:

- False tables and margin notes stay as Docling gives them in #10. E0 (#13) measures their cost first, and #69 fixes them with structure-aware chunking (#17).
- The OCR errors are accepted for now; they affect 74 of the 665 pages.

## E0 baseline, dev split (#13), 2026-12-16

Run `E0-dev-f83ad01-580361df` on the 35 dev questions of golden set v0. Report: [2026-12-16-f83ad01-E0-dev.md](../evals/reports/2026-12-16-f83ad01-E0-dev.md). Settings from `configs/experiments/E0.yaml`: fixed 512-token chunks, dense retrieval with `BAAI/bge-m3` to depth 50, the top 8 chunks sent to `openai/gpt-oss-120b` with prompt `answer_v2`, and answers graded by `qwen/qwen3.8-27b` with `judge_v1`, which is not yet calibrated.

### E0 method

- **Sample:** all 15 dev questions with a verdict other than `yes`: 11 `no` and 4 `partial`.
- **Check:** for each one, the question, the gold answer and evidence, the system answer, the judge's notes, and the 50 retrieved chunks with the rank of each evidence item. Each failure gets one main tag from §12.6. The report's own tag column is worked out from the numbers alone, so it can differ.

### E0 summary

| Tag | Meaning | Questions | Count |
| --- | --- | --- | --- |
| A1 | False refusal | q001, q006, q023 | 3 |
| R2 | Ranking miss | q007, q015, q016, q045 | 4 |
| G2 | Wrong number or condition | q004, q017, q042 | 3 |
| A2 | Answered an unanswerable | q026, q028 | 2 |
| V1 | Version confusion | q032, q047 | 2 |
| none | Answer correct, judge too strict | q044 | 1 |
| R1, P1, G1, C1 | | none | 0 |

| Question | Verdict | Tag | Evidence ranks | Cause |
| --- | --- | --- | --- | --- |
| q001 | no | A1 | 21 | declined; the evidence was below the 8 chunks sent |
| q004 | no | G2 (report: R1) | split across 1 and 12 | a chunk boundary cut the condition in half (see below) |
| q006 | no | A1 | 10 | declined; the evidence was just below the 8 chunks sent |
| q007 | partial | R2 | 30 | missed the 30-day limit for the Commissioner of Labour |
| q015 | partial | R2 | 2, 9, 46, 46 | missed the recovery methods and penalties, which ranked 9th and 46th |
| q016 | no | R2 | 18, 50 | said every business must pay EPF; the excluded employments ranked 18th |
| q017 | no | G2 | 6, 6, 6, 6, 10, 43 | read the minimum age of 14 (reg 5) as an exclusion |
| q023 | no | A1 | 16 | declined; the evidence was below the 8 chunks sent |
| q026 | no | A2 | none | answered about nominating children to receive a member's benefit |
| q028 | no | A2 | none | answered about EPF accounts when asked about ETF accounts |
| q032 | no | V1 | 1 | gave the regulations' three months next to the Act's six |
| q042 | partial | G2 | 7, 7 | left out the Minister's power to exempt a union by Order |
| q044 | partial | none | 2 | the question asked only about pregnant workers; the judge wanted nursing mothers too |
| q045 | no | R2 | 36, 43 | right conclusion for the wrong reason; the minimum-age sections ranked 36th and 43rd |
| q047 | no | V1 | 4, 18, 18 | answered from the pre-2018 text (28 days); the 2018 amendment ranked 18th |

### E0 findings

**Ranking is the largest cause.** In 8 of the 15 failures the evidence was in the top 50 but ranked below the 8 chunks sent to the generator: the 3 false refusals, the 4 ranking misses, and q047, where the amendment that changes the answer ranked 18th. When the evidence was missing, the generator mostly declined (A1) or answered from what it had (R2). Hybrid search (#18, E3) and a reranker (#19, E4) target these.

**A fixed chunk boundary split a condition (q004).** The 512-token chunker cut section 14(2) of the EPF Act after "during the five". The chunk at rank 1 starts "years immediately preceding his retirement, departure from Sri Lanka or death, as the case may be, was not liable to pay income tax", and the generator read that half-sentence as the rule: "not subject to income tax". The first half, with the exemption itself, ranked 12th. The retrieval metrics count this as R1 because no single chunk holds the whole quote. Structure-aware chunking (#17, E1) keeps sections whole.

**Version confusion.** q032 gave a three-month limit from the Industrial Disputes regulations next to the six months in the Act, without saying which applies. q047 answered from the Shop and Office Employees Act as it read before 2018. The post-2008 amendments added in #62 make this more likely until the current text ranks first.

**Answering a nearby question.** Both A2 failures answered a question close to the one asked: nominating children to receive a dead member's ETF benefit (q026), and EPF accounts instead of ETF accounts (q028). Abstention recall is 0.714 (5 of 7).

**Misread conditions.** q017 read reg 5's minimum age of 14 as an exclusion from the EPF, while the First Schedule's list of excluded employments ranked 10th. q042 left out the Minister's power to exempt a union by Order.

**The judge is too strict on q044.** The answer was correct and complete for the question asked; the judge marked it partial for leaving out nursing mothers, which the gold answer also covers. This is a case for judge calibration (#20).

**Citation markers.** 7 of the 27 answers wrote citations with full-width brackets (`【S1】`) instead of `[S1]`. Nothing parses citations yet; the citation checks in Phase 2 must accept both, or the prompt must fix the format.

### E0 decisions

Decided on 2026-12-16, from the E0 numbers:

- **Generator `max_completion_tokens`: 1,024.** E0's largest generator output was 641 tokens (p95 559, median 305), reasoning included; the longest visible answer was 242 tokens. 1,024 leaves room for longer answers without letting a runaway answer use the free plan's tokens. Set in `configs/default.yaml`.
- **`tokens_per_query_max`: 6,000.** E0 used at most 4,849 tokens per question (p95 4,846, mean 4,466), close to the §17.5 estimate of about 6,000. The CI eval gate (#16) adds it to `evals/thresholds.yaml`.
- **No change to the Phase 2 order.** Chunking (#17), hybrid search (#18) and reranking (#19) target the 9 failures traced to chunk boundaries and ranking.

## Layout cleanup (#69), 2026-12-20

Checked by the coding agent, for the maintainer to review. The cleanup (`chunking.layout_cleanup`, [src/verity_rag/ingest/layout.py](../src/verity_rag/ingest/layout.py)) targets the two P1 problems of the parsing spot-check: it turns 2-column false tables back into text, one item per row, and moves every margin note onto the body item beside it. It runs before chunking, so the parsed files don't change; the cleaned chunks are indexed as `+clean`.

### Spot-check pages

| Page | Problem in #10 | Table rows, off | Table rows, on | Result |
| --- | --- | --- | --- | --- |
| employees-councils-act p5 | false table | 7 | 0 | text |
| industrial-disputes-act p21 | false table | 7 | 0 | text |
| workmens-compensation-ordinance p16 | false table | 2 | 0 | text |
| factories-regulations p13 | real table, rows drift | 9 | 9 | stays a table; the row drift is not fixed |
| medical-wants-ordinance p16 | form | 6 | 6 | stays a table |

### Corpus

Across the 58 documents:

- 63 of the 157 tables are false tables, in 20 documents, and become text; 94 stay tables. A table whose first column is mostly field numbers ("1.", "(3)") is a form and stays a table.
- 1,428 margin notes are attached to body items.
- The parsed items go from 11,857 to 11,176.

### Retrieval with the cleanup off and on

Retrieval only, on the 35 dev questions of golden set v0 (28 scored), at `daeea9d`:

| Exp | Cleanup | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Report |
| --- | --- | --- | --- | --- | --- | --- |
| E1 | off | 0.570 | 0.662 | 0.450 | 0.395 | [E1](../evals/reports/2026-12-19-2d94652-E1-dev-retrieval.md) |
| E1-clean | on | 0.644 | 0.680 | 0.582 | 0.458 | [E1-clean](../evals/reports/2026-12-20-daeea9d-E1-clean-dev-retrieval.md) |
| E2 | off | 0.656 | 0.846 | 0.546 | 0.475 | [E2](../evals/reports/2026-12-19-2d94652-E2-dev-retrieval.md) |
| E2-clean | on | 0.635 | 0.790 | 0.597 | 0.489 | [E2-clean](../evals/reports/2026-12-20-daeea9d-E2-clean-dev-retrieval.md) |

With 28 scored questions, one question moves Recall@10 by about 0.036, and the 95% intervals in the reports overlap.

### Evidence on the pages the cleanup changes

45 of the dev questions' evidence items are on a page with a false table or a margin note. The rank of the first chunk that holds each one, out of 50 retrieved ("none": not retrieved):

In the top 10: 27 of the 45 in E1 and 28 in E1-clean; 39 in E2 and 34 in E2-clean.

| Question | Page | Change on the page | E1 | E1-clean | E2 | E2-clean |
| --- | --- | --- | --- | --- | --- | --- |
| q045 | shop-and-office-employees-act p5 | false table | 33 | 1 | 19 | 1 |
| q050 | trade-unions-ordinance p2 | false table | 4 | 1 | 5 | 1 |
| q023 | employees-trust-fund-act p7 | false table | 4 | 1 | 2 | 2 |
| q047 | shop-and-office-employees-act p9 | margin notes | 9 | 3 | 14 | 8 |
| q019 | employees-trust-fund-act p5 | margin notes | 6 | 3 | 2 | 2 |
| q017 | employees-provident-fund-regulations p2, 1 item | margin notes | 11 | 30 | 4 | 1 |
| q017 | employees-provident-fund-regulations p2, 3 items | margin notes | 11 | 28 | 4 | 22 |
| q017 | employees-provident-fund-regulations p15 | margin notes | none | none | 21 | 17 |
| q012 | employees-provident-fund-act p7, 2 items | margin notes | 9 | 10 | 6 | 9 |
| q014 | employees-provident-fund-act p7 | margin notes | 5 | 5 | 5 | 12 |
| q015 | employees-provident-fund-act p18, 2 items | margin notes | none | none | 10 | 16 |
| q016 | employees-provident-fund-act p21 | margin notes | none | none | 10 | none |

Items not listed kept their rank, or moved by one or two places without crossing the top-10 cutoff.

### Layout cleanup findings

**False tables.** As text, the evidence of q045 on shop-and-office-employees-act p5 ranks first with the cleanup, against 33rd in E1 and 19th in E2. The evidence of q050 moves to first as well, and q023's to first in E1-clean. q042's evidence, in a false table on trade-unions-ordinance p9, stays 10th or 11th.

**Margin notes with contextual headers.** With headers on, four questions on the EPF Act rank their evidence lower after the cleanup: q014 (5th to 12th), q015 (10th to 16th), q016 (10th to outside the top 50) and q012 (6th to 9th). On p21, both versions keep q016's quote in the chunk for section 47. Without the cleanup, that chunk has 404 tokens and starts with four copies of the amendment citation "[§ 9,1 of 1985.]" and the margin titles of sections 48 and 49. With it, the chunk has 507 tokens, starts with its own margin title "Interpretation.", and each citation follows the definition it belongs to. Why it ranks lower was not checked.

**Text that is not a margin note.** On employees-provident-fund-regulations p2, a Gazette citation printed as two short lines ("[Gazette No. 14, 200" and "16th October, 1964.]") and the date line "Colombo, October 29, 1958" sit left of the body column and are as narrow as margin notes. The cleanup attaches them to regulations 2 and 3, splitting the citation between the two, and the chunk boundaries move. Three of q017's four evidence items on that page fall from 11th to 28th in E1, and from 4th to 22nd in E2. How many pages have the same problem was not counted; the maintainer's review of the reattached notes (#69) is the check.

**Not changed by the cleanup.** Notes the parser merged into body text stay where they are, and the row drift in the real table on factories-regulations p13 is not fixed.

## Gate 1 operating point (#21), 2026-12-21

Chosen by the coding agent at the maintainer's request, for the maintainer to review. Gate 1 ([design §8.7](design/03-components.md)) declines before generation when the reranked chunks look weak: the best rerank score is below τ₁, or fewer than `min_passages` (2) of the chunks sent to the generator reach τ₂.

### Gate 1 method

Run `E8-dev-retrieval-a278921-0dde017d`: retrieval only, with E8's settings (`structure-512-v1+ctx`, hybrid search, rerank depth 50, top 8 sent to the generator), on the 105 dev questions of golden set v1: 82 with an answer, 20 unanswerable and 3 out of scope. `make sweep` replays gate 1 for every pair τ₂ ≤ τ₁ on a 0.01 grid, with no LLM calls. The run has no answers, so gate 1 is replayed alone. Report and precision–recall chart: [2026-12-20-a278921-E8-dev-retrieval-sweep.md](../evals/reports/2026-12-20-a278921-E8-dev-retrieval-sweep.md).

The grid step went from 0.05 to 0.01: the median best rerank score is 0.03 for questions without an answer against 0.66 for questions with one, so the useful thresholds all sit below 0.1, and at 0.05 the sweep showed one candidate.

### Chosen point

| τ₁ | τ₂ | Precision | Recall | F1 | False refusals | Declined |
| --- | --- | --- | --- | --- | --- | --- |
| 0.03 | 0.03 | 0.73 | 0.70 (16 of 23) | 0.71 | 0.073 (6 of 82) | 22 |

The rule is the design's: the best F1 among the points with false refusals at or below 10% (`evals.sweep.max_false_refusal`), and the lowest thresholds when points tie (τ₁ = 0.04 gives the same results). The values are in `configs/default.yaml`; `abstention.enabled` stays false there, because gate 1 needs the reranker and the default pipeline (E0) runs without it.

Questions with an answer that gate 1 declines:

| Question | Category | Best rerank score |
| --- | --- | --- |
| q006, EPF withdrawal at retirement age while still working | numeric_conditional | 0.029 |
| q022, when ETF contributions for a new hire begin | factoid | 0.027 |
| q068, the vote two unions need to merge | numeric_conditional | 0.164, but only one chunk reaches τ₂ |
| q075, a 12-year-old helping on the family farm | multi_hop | 0.015 |
| q095, ETF withdrawal at 62 | numeric_conditional | 0.011 |
| q096, ETF withdrawal after a disabling accident | multi_hop | 0.007 |

Questions without an answer that gate 1 lets through: q011, q040, q130, q131, q135, q140 and q148 (out of scope). Two of them, q130 and q131, score above 0.8: the corpus covers the topic but not the detail asked. Gates 2 and 3 (the generator's `NO_ANSWER` and the verifier) are what should decline those.

### Gate 1 limits

- **Small counts.** With 23 questions without an answer, one question moves recall by 0.043; with 82 with an answer, one question moves the false-refusal rate by 0.012. Points within 0.03 of F1 of each other are not distinguishable.
- **Gate 1 alone.** Gates 2 and 3 decline more answers, so false refusals for the whole pipeline will be higher than 7.3%. They are measured when the pipeline runs with gate 1 on.
- **Dev only.** The test split is not used for tuning; it measures the chosen point once.
- **Index.** The run uses the index parsed with Docling 2.159.0. Docling 2.159.1 (#85) merges two-line headings in 11 documents, which changes their section paths and contextual headers, so a re-ingest can shift these scores slightly.

## E8 full pipeline, smoke split (#23), 2026-12-21

Run `E8-smoke-a278921-6f5479ac` on golden set v1. Report: [2026-12-21-a278921-E8-smoke.md](../evals/reports/2026-12-21-a278921-E8-smoke.md). Settings from `configs/experiments/E8.yaml`: structure-aware chunks with contextual headers, hybrid search, the `BAAI/bge-reranker-v2-m3` reranker at depth 50, context assembly, `openai/gpt-oss-120b` with `answer_v2`, and the verifier (gate 3) on `openai/gpt-oss-20b`. Gate 1 is off in the run and replayed offline at the #21 operating point. Answers are graded by `qwen/qwen3.8-27b` with `judge_v1`, which is not yet calibrated (#20).

### E8 method

- **Sample:** all 8 smoke questions with a verdict other than `yes`: 6 `no` and 2 `partial`. The smoke set is 20 questions, 4 of them without an answer, so each count below is small.
- **Check:** for each one, the question, the gold answer, the system answer, the verifier's draft and checks, and the rank of each evidence item among the 50 reranked chunks. Each failure gets one main tag from §12.6.
- **Not a like-for-like comparison with E0:** E0 was analysed on the 35 dev questions of golden set v0, E8 on the 20 smoke questions of v1. The counts table shows both, but the shares are what to compare, and only loosely.
- **Latency:** this run reused the reranker scores saved by the E8 dev run (same index, query and model, so the same scores), which makes its retrieval latency (0.23 s at p50) meaningless. The reranker's cost on CPU is E4's 129 s per question at p95 on golden set v0.

### E8 summary

| Tag | Meaning | Questions | Count |
| --- | --- | --- | --- |
| cut-off | Answer cut off at the generator's token limit (not in §12.6) | q072, q120 | 2 |
| A2 | Answered an unanswerable | q026, q131 | 2 |
| G2 | Wrong number or condition | q089, q122 | 2 |
| R1 | Retrieval miss | q051, q071 | 2 |
| R2, P1, G1, C1, A1, V1 | | none | 0 |

| Question | Verdict | Tag | Evidence ranks | Cause |
| --- | --- | --- | --- | --- |
| q026 | no | A2 | none | answered about nominating a child for the death benefit; gate 1 at 0.03 declines it (one passage scores 0.048, two are needed) |
| q051 | no | R1 | not in top 50 | the six-month limit for the workman's application wasn't retrieved; the draft said there is no limit, and the verifier declined it |
| q071 | partial | R1 | 1, not in top 50 | answered the rule before confinement; the three months after it weren't retrieved |
| q072 | no | cut-off | 3, 7, 3 | no answer: the output hit `max_completion_tokens` (1,024) with the evidence in the top 8 |
| q089 | no | G2 | 5 | the draft accepted the false premise (the drink exclusion applies only to injuries that don't cause death), and the verifier declined it |
| q120 | no | cut-off | not in top 50 | no answer: the output hit the token limit; the evidence (s. 44A, petition to the Magistrate's Court) wasn't retrieved either |
| q122 | partial | G2 | 2, 2, 1 | left out "or at longer intervals if the Commissioner so orders" for chains and ropes |
| q131 | no | A2 | none | named authorised officers for reporting child labour; gate 1 passes it (top score 0.83, 13 passages above 0.03) |

Counts across runs, as a share of each run's failures:

| Tag | E0 dev, v0 (15 failures) | E8 smoke, v1 (8 failures) |
| --- | --- | --- |
| R2 ranking miss | 4 (27%) | 0 |
| R1 retrieval miss | 0 | 2 (25%) |
| A1 false refusal | 3 (20%) | 0 as a cause; 2 declines, see below |
| A2 answered an unanswerable | 2 (13%) | 2 (25%) |
| G2 wrong number or condition | 3 (20%) | 2 (25%) |
| V1 version confusion | 2 (13%) | 0 |
| cut-off | 0 | 2 (25%) |
| none (judge too strict) | 1 (7%) | 0 |

### E8 findings

**Ranking misses are gone from the sample.** E0's largest cause, evidence ranked just below the 8 chunks sent, doesn't appear: in every E8 failure where the evidence was retrieved, it ranked in the top 8. This matches the reranker's retrieval numbers on the 82 scored dev questions in the same run: Recall@10 0.843 and MRR@10 0.654.

**What's left of retrieval is a missing second piece.** q051 and q071 each needed a provision that never reached the top 50: the six-month time limit, and the three months after confinement. In q071 the first piece ranked first, so the answer was right as far as it went. Query rewriting (E5, #22) targets these.

**Two answers were cut off at the token limit.** q072 and q120 produced no answer because the generator's output, reasoning included, reached `max_completion_tokens` (1,024), which E0 set when its largest output was 641 tokens. E8 sends a longer assembled context and asks for multi-part answers, so the limit is now too tight for some questions. §12.6 has no code for this; it is tagged `cut-off` here.

**The verifier turned two wrong drafts into declines.** Both A1 declines in the run came from the verifier, and both drafts were wrong: q051's said there is no time limit, and q089's accepted the false premise. The metrics count them as false refusals (12.5% of answerable questions), but each replaced a confident wrong answer, the misinformation risk (OWASP LLM09, design §14.2) that the verifier is there to catch. Neither is a threshold problem, so they're tagged by their cause (R1, G2) rather than A1.

**Gate 1 at the #21 operating point catches one of the two A2 failures.** Replayed on this run, τ₁ = τ₂ = 0.03 with at least two passages declines q026, and also q003 and q128, which the generator already declined. q131 is about a topic the corpus covers closely (child employment), so retrieval scores are high and only the prompt or the verifier can catch it.

**A missing condition (q122).** The answer gave both intervals correctly but left out the Commissioner's power to allow longer intervals for chains and ropes, with all three evidence items in the top 2.

### E8 decisions

- **Gate 1 on at τ₁ = τ₂ = 0.03** in the full pipeline, as chosen in #21 (PR #102).
- **Raise the generator's `max_completion_tokens`** to stop the cut-offs, measured on the smoke set before it changes the default. Proposed as a follow-up, since it changes pipeline behaviour and the token budget.
- **No prompt change from this sample alone.** The two G2 failures and q131 are one question each; the calibrated judge (#20) and E5 come first.

## Ablations E4 to E7 (#22), 2026-12-22

Runs at commit `a278921` on golden set v1, one change at a time from E4 (structure-aware chunks with contextual headers, hybrid search, the reranker at depth 50, `openai/gpt-oss-120b` at medium reasoning effort, top 8 chunks). Table and chart: [evals/ablations.md](../evals/ablations.md). Answers are graded by `qwen/qwen3.8-27b` with `judge_v1`, which is not yet calibrated (#20).

### Ablation method

- **Answers:** E4, E6 and E7 answer the 20 smoke questions, 4 of them without an answer. One question moves correctness by 0.05 (0.025 for a `partial`), and every interval below is wide, so the findings are directions, not conclusions.
- **Retrieval:** E5 changes retrieval, so it runs retrieval only on all 105 dev questions (82 scored). It's compared with E4, whose retrieval covers the same 105.
- **Left out:** `llama-3.1-8b-instant` (ADR-011 keeps to active Groq models) and the two `gpt-oss-120b` reasoning-effort runs, dropped to save that model's daily quota.
- **Latency:** E4, E6-20b-high and E7 reused the reranker scores saved by E8's dev run (same index, query and model, so the same scores), so their retrieval latency is meaningless. E6-20b-low and E5 reused them for part of the run only. The reranker's real cost on CPU is E8's dev run: 114 s per question at p50 and 258 s at p95, retrieval alone.

### Ablation results

| Exp | Change from E4 | Correctness (95% interval) | Tokens per question | Cut off at the token limit |
| --- | --- | --- | --- | --- |
| E4 | none | 0.750 (0.575 to 0.925) | 3,577 | 0 |
| E6-20b-low | `gpt-oss-20b`, reasoning low | 0.650 (0.475 to 0.825) | 3,348 | 0 |
| E6-20b-medium | `gpt-oss-20b`, reasoning medium | 0.625 (0.450 to 0.800) | 3,671 | 1 |
| E6-20b-high | `gpt-oss-20b`, reasoning high | 0.125 (0.000 to 0.275) | 3,955 | 17 |
| E7-top5 | top 5 chunks | 0.700 (0.525 to 0.875) | 2,432 | 0 |
| E7-top12 | top 12 chunks | 0.675 (0.475 to 0.850) | 5,076 | 0 |

| Exp | Recall@5 | Recall@10 (95% interval) | MRR@10 | nDCG@10 | Paraphrase Recall@10 |
| --- | --- | --- | --- | --- | --- |
| E4 | 0.772 | 0.843 (0.771 to 0.912) | 0.654 | 0.533 | 0.808 |
| E5, + query rewrite | 0.784 | 0.867 (0.797 to 0.931) | 0.676 | 0.549 | 0.808 |

### Ablation findings

- **E6, generator swap:** `gpt-oss-20b` at low or medium effort answers 2 to 3 fewer smoke questions correctly than `gpt-oss-120b`, at about the same token count. It has its own daily limit, which makes it a fallback when the larger model's quota runs out, at some cost in quality.
- **E6-20b-high measures the token limit, not the effort level:** 17 of 20 answers stop at `max_completion_tokens` (1,024) before any answer text, because reasoning uses the budget. The comparison needs a run with a higher limit.
- **E7, context budget:** top 8 (E4) scores highest, top 5 one question lower at 32% fewer tokens, and top 12 one to two questions lower at 42% more. That fits the hypothesis that more context isn't always better, but the differences are within one or two questions.
- **E5, query rewrite:** Recall@10 rises by 0.024 and MRR@10 by 0.022, within the intervals. The hypothesis was a gain on paraphrase questions, and paraphrase Recall@10 doesn't move (0.808 both). The gain is on multi-hop (0.884 to 0.918) and numeric-conditional questions (0.800 to 0.900); false-premise questions drop (0.778 to 0.722). Each rewrite adds a `gpt-oss-20b` call and more candidates to rerank.

### Ablation decisions

- **Keep the defaults:** `gpt-oss-120b` at medium effort, top 8 chunks, query rewrite off. No change beats them within its interval on this sample.
- **Retest top 5 and query rewrite on more questions** before switching: top 5 saves about a third of the tokens per question, and query rewrite may help multi-hop questions.
- **Raise the generator's `max_completion_tokens`** and re-run E6-20b-high, as proposed in the E8 decisions above.

## Judge calibration (#20), 2026-12-23

Judge v2 (`qwen/qwen3.8-27b` with [evals/judges/judge_v2.md](../evals/judges/judge_v2.md)) against the 100 labelled answers in the calibration sheet. Confusion matrices: [report_v2.md](../evals/judges/calibration/report_v2.md). **It misses the κ ≥ 0.70 target on every criterion.**

### Calibration results

| Criterion | Cohen's κ (95% interval) | Disagreements | Main direction |
| --- | --- | --- | --- |
| Correctness | 0.65 (0.53 to 0.77) | 21 of 100 answers | 14 are `yes` in the labels, `partial` from the judge |
| Faithfulness | 0.68 (0.49 to 0.83) | 11 of 100 answers | 10 are `no` in the labels, `yes` from the judge |
| Citation support | 0.40 (0.19 to 0.62) | 50 of 256 pairs, in 26 answers | 43 are `no` in the labels, `yes` from the judge |

Intervals are bootstrapped over answers. For citations that keeps an answer's pairs together, because they tend to be wrong together. The correctness and faithfulness intervals include 0.70, so those two are close misses; citation support is a clear one.

### Calibration findings

- **Correctness, too strict on extras.** Most of the 14 `partial` verdicts are for leaving out something the gold answer adds but the question doesn't ask, such as nursing mothers when the question is about pregnant workers (c021, c064) or the Commissioner's poll (c062, c090, c093). The rubric already says "that the question asks for"; the judge doesn't hold to it.
- **Support, too lenient on the wrong Act.** The judge accepts an EPF rule cited to the ETF Act, or the reverse, when the wording is similar (c044, c048, c053, c089). It also accepts a source that covers only part of the sentence (c094, c099).
- **One answer weighs heavily.** c050 reads a list of covered employments as exclusions, and the judge accepts all 16 of its citations. Without it, citation κ is 0.52, still below the target.
- **Two labels look inconsistent.** c010 and c030 count the EPF Act as support for an ETF deadline, while c053 rejects the same kind of citation. They stay as labelled: changing labels after seeing the judge's verdicts would inflate κ.

### Calibration decisions

- **Runs keep judge v1**, and no judge-based limit goes into the eval gate. Faithfulness and citation precision stay out of the reports until a judge meets the target.
- **Correctness figures stay uncalibrated.** They come from judge v1, which this calibration didn't measure, so use them to compare runs, not as absolute quality.
- **Next prompt version:** say that gold-answer extras the question doesn't ask for never lower the grade, and that a source from a different Act doesn't support a sentence about this one. Changes should be drafted from one half of the sheet and measured on the other, so the prompt isn't fitted to the answers that score it.

## Reranker for serving (#112), 2026-12-24

The choice and the full comparison are in [ADR-012](adr/012-reranker-for-serving.md). This section covers how it was measured and gate 1 for the chosen reranker. Chosen by the coding agent at the maintainer's request, for the maintainer to review.

### Serving reranker method

- **Candidates:** the 50 chunks that hybrid search finds for each dev question, saved once, so every reranker orders the same lists. The scores of `bge-reranker-v2-m3` come from the same index.
- **Check:** the chosen setting then ran through the eval runner on 2 CPU threads: run `serving-dev-retrieval-b4bf812-f3ecaabb` ([report](../evals/reports/2026-12-24-b4bf812-serving-dev-retrieval.md)). It gives the same Recall@10 (0.768) and MRR@10 (0.523) as the comparison.

### Serving gate 1

`make sweep` on that run ([report](../evals/reports/2026-12-24-b4bf812-serving-dev-retrieval-sweep.md)), with the rule from #21: the best F1 with false refusals at or below 10%, then the lowest thresholds. The median best score is 7.3 for questions without an answer and 9.1 for questions with one.

| Reranker | τ₁ | τ₂ | Precision | Recall | F1 | False refusals |
| --- | --- | --- | --- | --- | --- | --- |
| `bge-reranker-v2-m3`, depth 50 (#21) | 0.03 | 0.03 | 0.73 | 0.70 (16 of 23) | 0.71 | 0.073 (6 of 82) |
| `ettin-reranker-32m-v1`, depth 20 | 7.6 | 1.0 | 0.65 | 0.65 (15 of 23) | 0.65 | 0.098 (8 of 82) |

- **Declined although there is an answer:** q023, q035, q041, q071, q075, q080, q095 and q106. Some are everyday questions, such as breaks for breastfeeding (q035).
- **Let through without an answer:** q011, q128, q130, q131, q135, q137, q138 and q148 (out of scope). Gates 2 and 3 have to decline those.
- **τ₂ does nothing here:** no value improves on τ₁ alone.

### Serving reranker limits

- **Tuned and measured on the same questions.** Depth and thresholds were chosen on the dev split, so expect somewhat worse on new questions.
- **Small differences.** One question moves false refusals by 0.012 and gate 1's recall by 0.043. The intervals of the small models overlap.
- **No room below the false-refusal limit.** Gate 1 alone uses 9.8 of the 10 points, and gates 2 and 3 add their own refusals.
- **`v0.5.0`'s test results don't describe the served pipeline:** they were measured with `bge-reranker-v2-m3` at depth 50.

## Served pipeline, smoke split (#106), 2026-12-24

The first answers from the pipeline the API serves: run `serving-smoke-0e7ddbf-212fd154` ([report](../evals/reports/2026-12-24-0e7ddbf-serving-smoke.md)). Written by the coding agent at the maintainer's request, for the maintainer to review.

| Metric | E8 | Served pipeline |
| --- | --- | --- |
| Answer correctness (uncalibrated judge) | 0.650 (0.450 to 0.850) | 0.750 (0.575 to 0.925) |
| Questions without an answer declined | 2 of 4 | 4 of 4 |
| Answerable questions declined | 2 of 16 | 2 of 16 |
| Answers cut off | 2 | 0 |
| Tokens per query, mean | 3,544 | 3,646 |

Four things changed at once: the reranker with its gate 1, the system prompt, and the output limit. The run can't say which one made a difference.

### Served pipeline output limit

**The higher limit wasn't needed in this run.** The longest output was 667 tokens, reasoning included, below the old limit of 1,024. The two questions that were cut off in E8 used 391 (q072) and 667 (q120) tokens. The new prompts or chance may explain that as well as anything. The limit stays at 4,096 as a safety margin, because unused tokens cost nothing.

### Served pipeline failures

| Question | Verdict | Tag | Cause |
| --- | --- | --- | --- |
| q041, q071 | no | A1 | gate 1 declined them; both were already known from the sweep |
| q051 | no | R1 | the evidence wasn't retrieved, and the answer says that the law sets no deadline, when it is six months |
| q120 | no | R1 | the evidence wasn't retrieved, as in E8; it names the wrong court |
| q015 | partial | G2 | left out the recovery and penalty rules |
| q048 | partial | G2 | left out that a woman can't be made to work at night against her will |

q051 and q120 are the serious ones: they give a wrong answer with citations, and the verifier let both through.

### Served pipeline limits

- **20 questions, 4 of them without an answer.** One question moves correctness by 0.05.
- **Latency here is too high:** the laptop was running tests at the same time, and the times include waits for Groq's rate limits. Take search times from the dev run (3.8 s at p95).
- **E6-20b-high hasn't been run again** with the higher limit.
- **Commits:** `0e7ddbf` and `b4bf812` were measured before the branches were rebased, so they aren't in `main`'s history. The pipeline code is the same; after `b4bf812`, only gate 1's thresholds in `serving.yaml` changed, to the values from its sweep.

## Judge v3 calibration (#110), 2026-12-25

Judge v3 ([evals/judges/judge_v3.md](../evals/judges/judge_v3.md)) with the same model, `qwen/qwen3.8-27b`. The 100 labelled answers are split by question into 41 to draft the prompt from and 59 to measure it on (`make calibrate HALF=measure`). Confusion matrices: [report_v3.md](../evals/judges/calibration/report_v3.md). **It misses the κ ≥ 0.70 target on every criterion.**

### Judge v3 results

Both judges on the same 59 answers, which cover 26 questions:

| Criterion | v2 κ (95% interval) | v3 κ (95% interval) | Difference (95% interval) |
| --- | --- | --- | --- |
| Correctness | 0.62 (0.44 to 0.78) | 0.67 (0.46 to 0.84) | +0.05 (-0.22 to 0.31) |
| Faithfulness | 0.72 (0.49 to 0.91) | 0.62 (0.36 to 0.83) | -0.10 (-0.33 to 0.13) |
| Citation support | 0.43 (0.24 to 0.60) | 0.56 (0.40 to 0.73) | +0.14 (-0.12 to 0.40) |

Intervals are bootstrapped over answers, 1,000 times, with the same resampled answers for both judges. Every difference includes zero, so these answers don't show that v3 is better or worse than v2. v2's 0.72 on faithfulness isn't a pass: on all 100 answers it was 0.68.

### Judge v3 findings

- **Correctness errors changed direction.** v2 graded 9 answers `partial` that the labels call `yes`. v3 does that to none, but gives `yes` to 6 answers labelled `partial` and 3 labelled `no`. Telling the judge to ignore extras also makes it miss conditions that matter.
- **Citation errors moved from lenient to strict.** Of the 149 pairs, v3 accepts 9 that the labels reject (v2: 22) and rejects 18 that the labels accept (v2: 7).
- **Faithfulness got stricter without catching more.** v3 still accepts 4 answers labelled `no` (v2: 5), and now rejects 5 labelled `yes` (v2: 1).

### Judge v3 limits

- **The held-out half isn't fully unseen.** v3's two main rules come from the findings on v2 above, which were made on all 100 answers, and most of the examples named there are in the measured half. That favours v3, and it still misses.
- **c010 and c030 were still labelled inconsistently,** and a majority of 3 runs wasn't tried. Both are in the [next section](#judge-v3-majority-of-3-runs-110-2026-12-26).

### Judge v3 decisions

- **Runs keep judge v1**, and faithfulness and citation precision stay out of the reports.
- **The judge-based metrics stay uncalibrated.** The README says so.

## Judge v3, majority of 3 runs (#110), 2026-12-26

The last two open points of the calibration: asking the judge again on borderline answers (design §12.3 step 6), and two labels that looked inconsistent. The same 59 answers and the same judge v3 as above. Report: [report_v3_majority.md](../evals/judges/calibration/report_v3_majority.md). **It still misses the κ ≥ 0.70 target on every criterion.**

### Majority results

| Criterion | v3, old labels | v3, corrected labels | v3, corrected labels, majority of 3 |
| --- | --- | --- | --- |
| Correctness | 0.67 | 0.67 | 0.67 |
| Faithfulness | 0.62 | 0.62 | 0.62 |
| Citation support | 0.56 | 0.60 | 0.60 |

- **Asking again changes nothing.** 16 of the 59 answers are borderline: graded `partial`, or with a faithfulness verdict that contradicts the verdicts on its citations. Three runs gave the same decisions on all 16.
- **So the disagreements aren't noise.** The judge reads these answers differently from the labels, and does so every time. Only another prompt or another model could move κ.
- **Two labels corrected.** In c010 and c030, the last citation supported a deadline of the Employees' Trust Fund with a section of the Provident Fund Act. The [labelling guide](labeling-guide.md) accepts a pair only when the cited source supports the sentence, and c053 was already labelled that way. Both changes also bring the labels closer to the judge, which is why the table shows the results before and after them.

### Majority decisions

- **Runs keep judge v1**, faithfulness and citation precision stay out of the reports, and the README keeps saying that the judge isn't calibrated.
- **No further prompt is drafted from these answers.** Both halves have been studied by now, so a v4 measured on them would look better than it is. It would need newly labelled answers.

## Higher output limit (#106), 2026-12-27

E8 ([report](../evals/reports/2026-12-26-c2d580e-E8-smoke.md)) and E6-20b-high ([report](../evals/reports/2026-12-25-c2d580e-E6-20b-high-smoke.md)) again at commit `c2d580e`, with the generator's `max_completion_tokens` at 4,096 instead of 1,024. The other rows are the earlier runs, at 1,024. Written by the coding agent at the maintainer's request, for the maintainer to review.

| Exp | Output limit | Correctness (95% interval) | Cut off | Correctness on the 15 questions E6-20b-high finished |
| --- | --- | --- | --- | --- |
| E8, before | 1,024 | 0.650 (0.450 to 0.850) | 2 | n/a |
| **E8, now** | 4,096 | 0.675 (0.475 to 0.850) | 1 | n/a |
| E6-20b-low | 1,024 | 0.650 (0.475 to 0.825) | 0 | 0.633 |
| E6-20b-medium | 1,024 | 0.625 (0.450 to 0.800) | 1 | 0.733 |
| E6-20b-high, before | 1,024 | 0.125 (0.000 to 0.275) | 17 | n/a |
| **E6-20b-high, now** | 4,096 | 0.525 (0.325 to 0.700) | 5 | 0.700 |

### Higher output limit findings

- **E8 hardly changes:** q072 was cut off before and is now correct, with 332 output tokens. Two other answers changed for the better (q089) or the worse (q070), and one `yes` became `partial` (q048). None of the finished answers needed more than 920 tokens, so these are changes from run to run, not effects of the limit.
- **q120 is still cut off:** it reached 4,096 tokens without finishing. In the served pipeline the same question took 667 tokens, so it probably ran on without stopping, and a higher limit wouldn't fix that. The run doesn't keep the text of a cut-off answer, so this isn't checked. The API treats a cut-off as a failed answer and shows the passages instead.
- **At high effort, the old limit hid most answers:** 11 of the 15 finished answers used more than 1,024 output tokens, reasoning included. The range is 625 to 2,926.
- **4,096 still isn't enough at high effort:** q015, q026, q051, q071 and q072 reached the limit without finishing. They are 5 of the 7 wrong answers.
- **High effort shows no gain where it finishes:** on those 15 questions it scores 0.700, against 0.733 at medium effort. That is one `partial` apart, so the two can't be told apart here.
- **The limit can't go much higher:** the longest prompt in the high-effort run has 3,786 tokens. With 4,096 for the output, one question can use 7,882 of the 8,000 tokens a minute that Groq's free plan allows.

### Higher output limit decisions

- **Keep medium effort.** High effort costs more tokens, fails more often and isn't more accurate on this sample.
- **Keep the limit at 4,096.** It costs nothing when an answer is short.
- **Two acceptance criteria of #106 aren't met:** E8 still has one cut-off answer, and cut-offs still cause most of E6-20b-high's failures. A higher limit isn't possible on the free plan, and neither setup is the one the API serves.

### Higher output limit caveats

- **20 questions, 4 of them without an answer.** One question moves correctness by 0.05.
- **The index changed between the runs:** it was parsed again with a newer Docling version. Retrieval differs on one dev question (q100), which isn't a smoke question.
- **Latency isn't comparable:** E8 reused the reranker scores saved by the E6-20b-high run, other jobs shared the CPU, and the times include waits for Groq's limits.

## Retrieval changes, question by question (#37), 2026-12-26

The reports give each run's own interval, and those overlap. Comparing two runs on the same questions is sharper, because some questions are hard for every setting and widen each run's own interval. These are the numbers behind the [write-up](write-up.md).

### Paired method

For every scored question, the metric after a change minus the metric before it, averaged, with a 95% bootstrap interval over the questions (10,000 resamples). The first seven rows use golden set v0, the last two golden set v1. E8's retrieval is the same as E4's. The numbers come from the runs in the [ablation table](../evals/ablations.md), with no new LLM or model calls.

### Paired results

| Change | Questions | Recall@10 (95% interval) | MRR@10 (95% interval) |
| --- | --- | --- | --- |
| E0 → E1, structure-aware chunks | 28 | −0.010 (−0.202 to +0.179) | −0.042 (−0.184 to +0.106) |
| E1 → E1-clean, layout cleanup | 28 | +0.018 (+0.000 to +0.054) | +0.133 (+0.038 to +0.246) |
| E1 → E2, contextual headers | 28 | +0.184 (+0.047 to +0.336) | +0.096 (+0.038 to +0.161) |
| E2 → E2-clean, layout cleanup with headers | 28 | −0.056 (−0.161 to +0.036) | +0.051 (−0.076 to +0.190) |
| E2 → E3, keyword search with RRF | 28 | −0.098 (−0.214 to −0.002) | −0.100 (−0.238 to +0.030) |
| E3 → E4, `bge-reranker-v2-m3` at depth 50 | 28 | +0.077 (+0.009 to +0.168) | +0.239 (+0.100 to +0.379) |
| E2 → E4, keyword search and the reranker together | 28 | −0.021 (−0.122 to +0.062) | +0.139 (+0.045 to +0.245) |
| E8 → E5, query rewrite | 82 | +0.024 (−0.006 to +0.067) | +0.022 (−0.004 to +0.058) |
| E8 → served pipeline, `ettin-reranker-32m-v1` at depth 20 | 82 | −0.075 (−0.140 to −0.012) | −0.131 (−0.216 to −0.048) |

### Paired findings

- **Contextual headers and the large reranker help:** both intervals exclude zero for each of them. The layout cleanup raises MRR@10 without headers, but no difference shows with them.
- **Keyword search lowers Recall@10 on its own,** by an interval that only just excludes zero. Together with the reranker, the pair raises MRR@10 and leaves Recall@10 about where E2 had it. The reranker wasn't measured on vector search alone, so these runs can't say whether keyword search earns its place.
- **Structure-aware chunks and query rewriting show no measurable effect.** E2 needs E1's section paths for its headers, so E1 stays.
- **The small reranker costs quality on both metrics,** as [ADR-012](adr/012-reranker-for-serving.md) accepts.

### Paired limits

- **Nine changes, two metrics each:** with 18 intervals at 95%, one excluding zero by chance alone wouldn't be a surprise. Keyword search's is the closest to it.
- **28 questions in the first seven rows.** Every question is a dev question, and the settings were chosen on those.

## Fixed or agentic retrieval (#33, #146), 2026-12-29

Does it help to let a model search in steps, and does it help enough to pay for it? E9 answers that on 20 dev questions of golden set v2, 10 of them multi-hop. E10 is a router that sends only some questions to the agentic search. All numbers are in [evals/modes.md](../evals/modes.md).

### Agentic retrieval method

- **The same pipeline except for the search.** In both modes `gpt-oss-120b` writes the answer from at most 8 passages, without the verifier, and the same judge grades it. In the agentic mode `gpt-oss-20b` searches first, with up to 6 tool calls.
- **Three fixed runs and two agentic ones.** The plan was three of each. An agentic question takes 6 to 7 requests of the searching model and the free plan allows 100 a day, so a run takes more than a day. The third was left out to keep the release date.
- **Earlier agentic runs don't count.** The provider had rejected malformed tool calls, which ended some searches early. Since #164 a rejected call is asked for again, and the agentic runs were repeated. In the two runs reported here it happened in 2 of 40 searches, and the search went on both times.
- **The router needs no run of its own.** It reads the question's wording and picks 8 of the 20 questions, 6 of them multi-hop. Its rows combine the results of the two modes.

### Agentic retrieval findings

- **Agentic search didn't do better on any question.** Correctness is 0.49 against 0.62, a paired difference of -0.14 (95% interval -0.28 to -0.02). On the multi-hop questions, where it was expected to win, it is 0.47 against 0.62 (-0.14, -0.34 to 0.00).
- **It costs about 5 times the tokens:** 15,646 against 3,163 a question. Each step sends the whole conversation again, and it rarely stopped early: 33 of 40 searches used all 6 calls, most of them `search`.
- **It found different passages, not more of the evidence.** 41% of the passages it sent in the first run and 33% in the second weren't among the fixed pipeline's, but the share of the evidence sent is the same: 0.68 in both modes. Of the 18 questions with an answer, it sent more of the evidence on 3 in the first run and 2 in the second, and less on as many.
- **More evidence didn't fix an answer.** The questions where it sent more (q057 and q075 in both runs, q101 in one) were wrong in both modes, so searching isn't what they fail on.
- **The router saves tokens but gains nothing:** correctness 0.60 against 0.62 for fixed search, with 7,318 tokens instead of 3,163.

| Question | Fixed | Agentic | What happened |
| --- | --- | --- | --- |
| q032, time limit for a labour tribunal | right 3 of 3 | wrong 2 of 2 | It also found a regulation with a three-month limit and gave both. The Act's six months is the right answer |
| q155, minimum wage with an allowance | right 3 of 3 | declined 2 of 2 | The passage saying that an allowance counts towards the minimum wage wasn't among those it sent |
| q104, contractor injured at a factory | partly right 2 of 3 | declined, then wrong | In the first run it sent none of the evidence. In the second it sent all of it, and the answer was close to the fixed pipeline's partly right one: it left out the same condition, but the judge was stricter |

### Agentic retrieval decisions

- **The live app keeps the fixed pipeline.** Agentic search is no better and costs more. Quality aside, the verifier needs the same model, so the free plan's 100 requests a day would allow about 13 agentic questions.
- **The router stays off** (`agent.route`). It could only be worth its tokens if the agentic search were better on the questions it picks.
- **Both stay in the code, off by default,** so that they can be measured again with another model or other documents.

### Agentic retrieval limits

- **20 questions and 2 agentic runs.** The interval on correctness only just excludes zero, and the one on multi-hop questions reaches it. This shows no sign of a gain, and too little to say how large the loss is.
- **A small model does the searching.** A stronger one might search better. The free limits decided that choice.
- **Only correctness was judged.** Design §8.12 also names faithfulness and citation precision. Judging those would have needed more of the judge's daily limit.
- **The seconds aren't comparable.** They include waiting for rate limits, and some searches came from the cache.
- **The router's rows use the first two fixed runs,** and the fixed row uses all three, so differences of a few hundredths between them mean nothing.
