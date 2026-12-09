---
status: accepted
date: 2026-12-09
---

# Corpus: Sri Lanka's Labour Code, English texts, metadata only

## Context and problem statement

Verity RAG needs a public corpus of 500–2,000 pages that real people ask questions about, ideally with tables and scanned pages, that we may legally use ([§0](../design.md#0-tldr), [§8.1](../design/03-components.md#81-source-registry-and-fetcher)). The design's default is a country's employment and labour regulations. Which country's, in which language, and may we commit the PDFs?

## Considered options

- Sri Lanka: the Department of Labour's *Labour Code of Sri Lanka*, English texts
- India: the four Labour Codes (Wages, Industrial Relations, Social Security, Occupational Safety and Health) with their rules
- United Kingdom: employment legislation from legislation.gov.uk, under the Open Government Licence

## Decision outcome

Chosen option: "Sri Lanka", because it is the maintainer's choice of jurisdiction and it fits the design best. It is messier: four of the documents are scanned with no text layer, most Acts carry margin notes and amendment references, and the regulations include forms and tables, such as the compensation schedules in the Workmen's Compensation regulations. The UK texts are all born-digital, so they would not exercise OCR.

- **Corpus:** the 45 English documents in the [Labour Legislations](https://labourdept.gov.lk/labour-legislations/) table, in seven chapters: labour relations; terms and conditions of employment; women, young persons and children; safety and workmen's compensation; social security (EPF, ETF, gratuity); foreign employment; estates and miscellaneous. That is **665 pages**. The registry is [`corpus/sources.yaml`](../../corpus/sources.yaml).
- **Scanned pages:** 74 pages in 4 documents have no text layer: the Shop and Office Employees Act and its regulations, and the Employment of Women, Young Persons and Children Act and its regulations.
- **Language:** English (`en`). Index with the PostgreSQL `english` text-search configuration ([§8.4](../design/03-components.md#84-indexing)) and OCR with Tesseract's `eng` language pack ([§8.2](../design/03-components.md#82-parser)). The Sinhala and Tamil texts on the same page are out of scope.
- **License:** the [Intellectual Property Act No. 36 of 2003](https://www.nipo.gov.lk/web/images/pdf_downloads/act/chapter_1.pdf), section 8(b), says that no protection extends "to any official text of a legislative, administrative or legal nature, as well as any official translation thereof". The statute text can be used freely. The Department's [disclaimer](https://labourdept.gov.lk/disclaimer/) says the site's content is protected and that "unauthorized use, reproduction, or distribution is prohibited", which may cover the compilation's own layout, headings and margin notes.
- **What is committed:** metadata only. The PDFs are not committed or redistributed; the fetcher downloads them from the official URLs. Answers quote short passages with page citations and link to the original, with a "not legal advice" notice ([§15.3](../design/07-security-and-privacy.md#153-legal)).

### Consequences

- Good, because the corpus is real, official and 665 pages long, with scanned pages, tables, forms and margin notes, so ingestion, OCR and citations face the problems the design is built to measure.
- Good, because committing only metadata avoids redistributing the compilation, whatever its copyright status.
- Bad, because the compilation dates from about 2010 and cites amendments only up to 2008. Later Acts, such as the minimum-wage amendments of 2021, 2024 and 2025, are missing until [#62](https://github.com/dileepadev/verity-rag/issues/62) adds them, so answers on those topics can be out of date.
- Bad, because the site's Download buttons point to `http://../downloads/labour_code/N.pdf`, which doesn't resolve. The registry uses the working form, `https://labourdept.gov.lk/downloads/labour_code/N.pdf`. If the site changes it, the fetcher will fail and the registry must be updated.
- Bad, because the PDFs carry no version metadata. `version_label` records the edition and the PDF's file date, and `effective_date` is `null` unless the document states one, which only the National Minimum Wage of Workers Act, No. 3 of 2016 does (January 1, 2016).

## More information

- Issue: [#6](https://github.com/dileepadev/verity-rag/issues/6). Follow-up: [#62](https://github.com/dileepadev/verity-rag/issues/62) (post-2008 amendments).
- Design: [§8.1](../design/03-components.md#81-source-registry-and-fetcher), [§8.4](../design/03-components.md#84-indexing), [§15.3](../design/07-security-and-privacy.md#153-legal).
- The page counts, the scanned-page check and the file dates were measured on 2026-12-09 from the 45 PDFs as downloaded that day.
