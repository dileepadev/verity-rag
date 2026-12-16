# Error analysis

Failures found in each major run, tagged with the categories in [design §12.6](design/05-evaluation.md#126-error-analysis), with counts kept across runs. The first entry is the parsing spot-check from #10, which came before any eval run. Every one of its findings is category P1 (parsing error).

## Runs

| Run | Date | What was checked | Main finding |
| --- | --- | --- | --- |
| Parsing spot-check (#10) | 2026-12-15 | 30 pages against their page images | No body text lost; margin notes and false tables are the main P1 problems |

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

### Open for the maintainer

- Whether to fix false tables and margin notes in #10, or to keep #10's output as Docling gives it and fix both with structure-aware chunking (#17), with E0 measuring their cost first.
- Whether the OCR errors are acceptable for 74 of 665 pages, or need a better OCR setting.
