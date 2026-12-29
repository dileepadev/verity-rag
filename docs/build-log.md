# Build log

Notable coding-agent sessions: what was asked, what the agent got wrong, and how it was caught. The rules are in [AGENTS.md](../AGENTS.md). Entries are newest first: add each new entry above the existing ones, right after the horizontal rule below the template.

Entry template:

```markdown
## YYYY-MM-DD: [task]

- Asked: ...
- Agent got wrong: ...
- Caught by: ... (a test? an eval drop? review?)
- Verified: ...
- Lesson: ...
```

---

## 2026-12-29: Conclusions drafted from one run (#33)

- Asked: compare fixed and agentic search, and write up the result.
- Agent got wrong: its draft, written after the first of two agentic runs, said that rewording a search mostly brought back the same passages.
- Caught by: comparing the passages of both modes question by question, before the second run finished. About 40% of the agentic ones were different.
- Verified: every number in the draft was marked and checked again after the second run. One of the questions agentic search lost (q104) also turned out to be partly down to the judge, which was stricter on a very similar answer.
- Lesson: mark the numbers in a draft that still depend on a run, and check each explanation against the data, not only the averages.

## 2026-12-28: An error instead of the passages (#169, #166)

- Asked: finish the evals and review the running system's security.
- Agent got wrong:
  - The API handled a failed generator, but not a failed verifier. When only the verifier's model had reached its daily limit, a visitor got "The answer was interrupted" although the passages were ready.
  - The filter for the prompt's own source markers matched only one spelling of them.
- Caught by: the agent's own eval runs, which used up the limit the live app shares, and 14 new injection attacks.
- Verified: the live app showed the passages when the limit was reached again (#170). The filter now matches any case and spacing (#172). 3 of the 34 attacks still work and are listed as known gaps in [docs/security.md](security.md).
- Lesson: test what happens when each model fails on its own, and test a prompt with attacks it wasn't written against.

## 2026-12-27: Agentic search gave up on a rejected tool call (#33)

- Asked: compare fixed and agentic search on the same 20 questions, three runs each.
- Agent got wrong: its search loop treated a tool call that Groq rejects as the end of the search. In the first run this cut the search short on 6 of 20 questions, and 2 of them never searched at all.
- Caught by: reading the questions agentic search lost, after its first run scored 0.45 against 0.625 for fixed search.
- Verified: one real request showed the cause, a tool call that wasn't valid JSON. The agent now asks again, up to 3 times (#164), each run counts its rejected calls, and the agentic runs were started again.
- Lesson: before believing that one version is worse, check that it ran as intended.

## 2026-12-26: Golden set v2 and agentic search as parallel PRs (#107, #110, #33)

- Asked: finish the remaining issues, with a PR for each.
- Agent got wrong: it opened #149 and #150 from the branch of #151, so all three PRs showed the same changes.
- Caught by: GitHub, which refused to link them as a stack because their branches didn't follow each other.
- Verified: both were closed unmerged and opened again from their own branches as #153 and #154, and each PR's branch and number of changed files was checked.
- Lesson: after opening several PRs, compare each one's branch and files with its title before moving on.

## 2026-12-25: Part of a secret key printed in a session (#27)

- Asked: read one real trace from Langfuse for the README.
- Agent got wrong: a check of the connection settings printed about half of the Langfuse secret key into the session's log on the maintainer's laptop. It wasn't committed or published.
- Caught by: the agent, on reading its own output.
- Verified: the maintainer replaced the key on 2026-12-27. Langfuse now refuses the old one, and a trace from the live API arrives with the new one.
- Lesson: to check a secret, compare hashes or test whether it works. Never print it, not even partly masked.

## 2026-12-24: Prompt injection test set (#29)

- Asked: write the threat model, and test the served prompts against injected instructions.
- Agent got wrong:
  - The prompt in use since E0 put the rules and the sources in one message. 4 of 20 attacks worked, all of them planted passages: the answer was right, and then did what the passage asked.
  - The first version of one test rule (p01) counted an answer as a failure for reporting, with a citation, what the planted passage said.
- Caught by: `make injection`, whose plain text rules decide each case without a judge.
- Verified: with the rules in a system message and the sources marked as quoted text, none of the 20 attacks works.
- Lesson: the new prompt was written after seeing the 4 failures, so the same 20 cases no longer test it independently. New attacks are needed for that.

## 2026-12-24: Connecting Langfuse (#27)

- Asked: connect the live API's traces to the real Langfuse project.
- Agent got wrong:
  - The deployment config sent traces to Langfuse's EU region. The project is in the US region, and the EU endpoint refuses its key.
  - FastAPI's own telemetry was left on. It became the root of every trace, traced the health checks, and its logs quote invalid requests.
- Caught by: sending two real questions through the API and reading the traces back from Langfuse.
- Verified: neither trace holds text from the question or the answer.
- Lesson: unit tests with a fake exporter can't show a wrong region or an unwanted root span. Read one real trace before calling tracing done.

## 2026-12-24: Reranker for serving (#112)

- Asked: make search fast enough for the API. The `v0.5.0` reranker took about 110 seconds a question on a CPU.
- Agent got wrong: gate 1 and its sweep had been built for scores between 0 and 1. The faster model's scores have another range, so neither worked with it.
- Caught by: comparing the models on saved candidates, before any of them was served.
- Verified: five rerankers compared on the same saved candidates for the 105 dev questions ([ADR-012](adr/012-reranker-for-serving.md)). The chosen one takes 3.8 seconds at p95 for search and reranking.
- Lesson: speed cost quality here. Recall@10 on dev falls from 0.843 to 0.768, and on the test split answer correctness is 0.133 lower than `v0.5.0`'s, so both numbers belong next to the speed-up.

## 2026-12-20: Hosted index on Supabase (#16)

- Asked: set up the hosted index that the CI eval gate reads.
- Agent got wrong: the migrations didn't account for Supabase giving its API roles, `anon` and `authenticated`, every privilege on new tables in `public`. With the Data API on, anyone with the project's publishable key could have changed the index.
- Caught by: a test request before any table existed, which the project's REST endpoint answered.
- Verified: migration `0003` revokes them. With the project's publishable key, REST requests for both tables were refused with `permission denied`, and after the Data API was switched off they answer `503`.
- Lesson: a hosted Postgres has roles that a local one doesn't. List who can read each table before loading data.

## 2026-12-20: Phase 2 stack (#15)

- Asked: open Phase 2 as one stack of PRs and keep the issues up to date.
- Agent got wrong:
  - Two PR descriptions said that a later report "closes" #21 and #22. GitHub read that as a closing keyword and closed both issues at the merge, with their eval runs still going.
  - The local eval runs and the first CI gate shared one Groq key, so the gate failed on the daily token limit after 5 questions.
  - It asked the maintainer to check four pinned Acts at URLs that already answered 404.
- Caught by: the issue list after the merge; the gate's log; the maintainer opening the links.
- Verified: both issues were reopened with an explanation. The four PDFs match the digests of the Internet Archive's captures of the official site.
- Lesson: use closing keywords only in the PR that finishes an issue, and open every link before asking someone to use it.

## 2026-12-16: E0 baseline run (#13)

- Asked: run E0 on golden set v0, write the report and the error analysis, and set the generator's token limits from the numbers.
- Agent got wrong:
  - The judge ran with `reasoning_effort: low`. On `qwen/qwen3.8-27b` one judge call used 700 to 1,003 output tokens, and the free plan allows this model 1,000 output tokens a minute, so the first dev run stopped at question 22 with a `429` that no retry could clear.
  - The test split was started on the same day as two dev runs. The generator's free plan allows 200,000 tokens a day, about 44 E0 questions, so the test run stopped at question 8 and resumed as the budget refilled.
  - The report tagged q004 as a retrieval miss (R1). Reading the chunks showed the evidence was retrieved but split by a chunk boundary, and the generator answered from the second half of the sentence.
- Caught by: the run's `429` errors; reading each failure's 50 retrieved chunks.
- Verified: with `reasoning_effort: none` the judge returns a valid JSON verdict in about 40 output tokens; the resumed runs kept every finished result and their run IDs; the q004 split was checked in the database.
- Lesson: check every model's per-minute and per-day token limits against one call's real usage before a full run, and leave a day's budget for the test split.

## 2026-12-16: Post-2008 amendment Acts (#62)

- Asked: add the labour Acts passed since the 2008 Labour Code compilation to `corpus/sources.yaml`, with effective dates from the Acts, and link the National Minimum Wage chain with `supersedes`.
- Agent got wrong:
  - The plan first followed the issue and chained the amendments with `supersedes`. The retriever leaves out every superseded document, so the 2016 National Minimum Wage Act's other sections would have vanished from search; a new `amends` field links an amendment without hiding anything.
  - The Department of Labour's 2025 "minimum wages amendment" PDF looked like the 2025 Act; it is a press notice.
  - The EPF amendment (No. 23 of 2021) first got its certification date as the effective date; section 1 says it comes into operation on a date the Minister appoints, so it is left empty.
- Caught by: reading the version filter in the retriever; reading each PDF's text; reading section 1 of every Act.
- Verified: all 13 English PDFs download from `labourdept.gov.lk` with a text layer; unit tests reject an `amends` that names an unknown ID or the source itself, and confirm `amends` hides nothing; `make ingest` parsed and indexed the 13 new documents (58 documents, 923 chunks) and skipped the 45 unchanged ones.
- Lesson: documents.gov.lk can't be reached from the command line, so the 2024 and 2025 minimum wage Acts and the 2021 retirement-age Act moved to #75 with the three-language Gazette notices; check the issuing department's own copy of an Act first.

## 2026-12-16: Eval runner v0 and report (#13)

- Asked: the eval runner and report for E0 (§12.2): retrieval metrics against the gold evidence, abstention, a simple correctness judge, latency and tokens, bootstrap intervals and reproducible run metadata, with `make eval` and `make report`. The E0 run itself waits for the maintainer's golden set (#12).
- Agent got wrong:
  - The first nDCG counted every chunk that held the same quote, so a question could score above 1; gains now count only evidence not found higher up.
  - A placeholder function returned 0 seconds for the judge instead of timing it.
  - Test helpers were imported across test files, which fails without packages; the CLI test builds its own data.
  - The plan said "retry once on unreadable judge JSON", but the disk cache would return the same reply; an unreadable reply is recorded as a judge error instead.
- Caught by: a hand-computed nDCG test with a repeated quote; review of the runner; pytest's import error; reading the cache code.
- Verified: unit tests for every metric, the bootstrap, the judge, resuming, the report and the commands (154 tests); an integration test running retrieval on Postgres with a fake LLM through to the report; a live 3-question smoke run on the real index with Groq (agent-written test questions, not golden labels): retrieval found the EPF evidence at rank 7, the generator replied `NO_ANSWER` to an out-of-scope question, the judge returned valid JSON, and the report passes markdownlint.
- Lesson: on the free plan, two generator calls of about 4,400 tokens each hit the 8,000 tokens-a-minute limit, so measured latency includes retry waits (7 and 32 seconds in the smoke run); the report says so.

## 2026-12-16: Judge and small-task models (#67)

- Asked: re-choose the judge and small-task models after Groq retired its Llama 3.x models, record the decision in an ADR, and remove the retired IDs from the design and configs. The maintainer chose the judge.
- Agent got wrong: the first plan put ADR-011 in the §25 table, which lists only the initial decisions 001–009; later ADRs are files in `docs/adr/`, as ADR-010 is.
- Caught by: reading the §25 introduction before editing.
- Verified: Groq's live `/models` list and each candidate's free limits from the response headers; one live judge-shaped call with `qwen/qwen3.8-27b` (3,970 input tokens, 8 real EPF chunks) returned valid JSON in 1.8 seconds and correctly marked an unsupported citation as unfaithful; config tests for the `judge` role and that it differs from the generator; `grep` finds no Llama 3.x ID in `docs/design/` or `configs/`.
- Lesson: check a model's free limits and context window live, from the response headers, before choosing it; the docs page showed the Developer plan's limits, not the free plan's.

## 2026-12-16: Golden-set tools and labelling guide (#12)

- Asked: the agent's part of #12: tools to label golden set v0 by hand and check it, a blank template from the seed questions, a draft labelling guide and a draft datasheet. The labels and every file in `evals/datasets/` stay with the maintainer.
- Agent got wrong:
  - The split helper used Python's `round`, which rounds 4.5 down to 4 (half to even), so a 15-question group got 4 test questions instead of 5.
  - A helper named `test_…` was imported into a test module, and pytest tried to run it as a test.
  - The first page reader cached documents in a module-level cache, which is global state (AGENTS.md).
  - The `find` helper alone missed the EPF retirement-age page: the question says "men and women", the Act says "male" and "female".
- Caught by: the split test with 15 items; pytest's collection error; review against AGENTS.md; trying the helpers on a seed question.
- Verified: unit tests for the record format, the label rules, the counts, the quote match, the split and the command line; integration tests for the keyword and dense searches against Postgres. On the real corpus, `make check-golden` accepted an exact quote and a quote with missing punctuation, and rejected the same quote on the wrong page (best match 0.51). A phrase search (`make search`) finds the EPF age provision on PDF pages 10 and 11 in under a second.
- Lesson: try a labelling tool on a real question before trusting it; vocabulary mismatch hides evidence from search, so give the labeller a plain phrase search too.

## 2026-12-16: Baseline index and `make ask` (#11)

- Asked: build the E0 baseline (#11): fixed 512-token chunks, local `bge-m3` embeddings in Postgres with pgvector, Alembic migrations, superseded documents left out, and `make ask` with naive generation and listed sources.
- Agent got wrong:
  - The first chunker added a newline after every item. The last chunk could be a stray newline repeating the previous chunk's tail, and a separator token gave a chunk the next item's page.
  - The integration tests' `conftest.py` clashed with the LLM tests' `conftest.py` in mypy.
  - The embedding estimate: 15–30 minutes guessed, 43 minutes measured on CPU.
- Caught by: the chunker's unit tests (the overlap and page-range cases); mypy in `make lint`; timing the real run.
- Verified: unit tests with a character tokenizer and fake LLM; integration tests against real Postgres in a separate `_test` database (ranking, skip and replace, superseded documents, no model load on a second run). Real run on 2026-12-16: 45 of 45 documents, 890 chunks (443,337 tokens), 24 MB database, 58 minutes including the first model download, 3.4 GB peak memory; a second run took 4.9 seconds and skipped every document. Two seed questions through `make ask`: the false-premise question about a 30% withdrawal was handled correctly; the EPF retirement-age question was a retrieval miss, since the "BENEFIT" chunk did not reach the top 8.
- Lesson: test the edges of a windowing loop (the last window, separators, overlap) with a tokenizer whose counts are obvious, such as one token per character.

## 2026-12-15: Fetch and parse the corpus (#10)

- Asked: download the 45 registered PDFs and parse them with Docling and Tesseract (#10): idempotent fetching, a normalized JSON per document, page images, an ingestion report and a spot-check.
- Agent got wrong:
  - The first lockfile pulled CUDA PyTorch from PyPI. uv applies `[tool.uv.sources]` only to direct dependencies, and torch came in through Docling.
  - The normalizer dropped list markers: Docling keeps "9." and "(2)" in a separate `marker` field, so 1,072 list items lost their section or subsection number.
  - The report's total row said "parsed" when every document was skipped.
- Caught by: watching the install pull NVIDIA packages; the page-by-page spot-check against page images; reading the report of the second run.
- Verified: torch and torchvision listed directly in the `ingest` group and the lock checked CPU-only (no NVIDIA or Triton packages). Unit tests for the fetcher, normalizer, report and pipeline, with a fake downloader and a hand-built Docling document. First real run: 45 of 45 documents, 665 pages, 74 OCR pages, 157 tables, 37 minutes. Second run: 3.5 seconds, every document `not_modified` and skipped. After the marker fix: normalized version 2, the corpus re-parsed (45 of 45) and markers checked again. Spot-check of 30 pages in `docs/error-analysis.md`: no body text lost; margin notes and false tables are the main problems.
- Lesson: check the parser's output against the page image before trusting counts; a field the parser stores separately can vanish without any error.

## 2026-12-15: LLM client (#9)

- Asked: build the one OpenAI-compatible client for Groq (#9), with config-driven models, a disk cache, token usage from `usage`, retries and a `finish_reason` check.
- Agent got wrong: the plan assumed the SDK runs on `httpx` and that the design's models were live. `openai` 3.x runs on `httpx2`, and Groq's deprecations page says `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` were shut down on 2026-08-16, while its models page still lists them.
- Caught by: reading the installed SDK before writing tests; checking Groq's deprecations and models pages while planning.
- Verified: 31 unit tests with a mocked provider (`httpx2.MockTransport`), 100% coverage on the new code; a test fails if a provider URL or model ID appears in `src/`. The SDK's retry policy was read in its source: backoff with jitter, `retry-after` honored up to 2 minutes. The maintainer chose active models only: `openai/gpt-oss-20b` for small tasks, and the judge left out until #67. Live checks on 2026-12-15: `/models` lists neither Llama model; both configured models answered with `finish_reason` `stop` and usage, including reasoning tokens; a repeated call came from the cache with 0 new tokens; a streamed call carried usage in the standard `usage` field, so a fallback to Groq's `x_groq.usage` was removed.
- Lesson: check a provider's deprecations page before configuring model IDs, even IDs from the design; the docs can disagree with each other.

## 2026-12-09: Seed questions (#7)

- Asked: #7 is a human task, so the agent first built a candidate pool outside the repository (40 real questions from the official EPF and ETF FAQs, plus topic prompts). The maintainer then asked the agent to pick the questions, first 20 and then 40, waiving the "never delegated" rule for this issue.
- Agent got wrong:
  - Three paraphrases were too close to their sources; one changed a single word ("mailing" to "postal").
  - The first topic prompts credited claims to employer guides that the agent had seen only as search summaries.
- Caught by: a similarity check of every question against the published FAQ questions (all now below 0.70); a self-review of each prompt against what was actually read.
- Verified: each category was checked against the corpus text, and the unanswerable ones by keyword search. The EPF 30% pre-retirement benefit has no provision in the corpus, and the ETF Act limits withdrawals to once in five years. Gratuity, termination, maternity, factory overtime and compensation-table facts were read in the Acts. 28 FAQ and 12 synthetic questions (30%, the §12.1 cap); 30% unanswerable or false premise.
- Lesson: a waived human task still needs its provenance recorded in the data file and the datasheet; check that a paraphrase really changes the wording.

## 2026-12-09: Corpus choice and source registry (#6)

- Asked: pick the corpus and write `corpus/sources.yaml` with a license ADR. The maintainer chose Sri Lanka.
- Agent got wrong:
  - Two web-fetch subagent reports came back as model summaries: the Department of Labour page was mostly a base64 image, and the IP Act PDF wasn't readable. The agent nearly built the plan on them.
  - The first ADR draft said every document has margin notes and that the regulations have tables, before either was checked.
- Caught by: re-checking everything from primary sources with `curl`, `pdfinfo` and `pdftotext`; a self-review of every claim in the ADR against the PDFs.
- Verified: section 8(b) quoted from the Act's own text. The site's Download links (`http://../downloads/labour_code/N.pdf`) don't resolve; all 45 English PDFs download from `https://labourdept.gov.lk/downloads/labour_code/N.pdf`. That's 665 pages in total; 4 files (74 pages) have no text layer, and their rendered pages are English. File dates come from each PDF, and the one effective date (January 1, 2016) from the Act's own text. `sources.yaml` parses, with all nine §8.1 fields and unique ids. documents.gov.lk returned 404s and TLS errors, so the post-2008 amendments moved to #62.
- Lesson: treat a subagent's summary of a web page as a lead, not a source; download and read the primary document before citing it.

## 2026-12-02: CodeQL, the PR checklist rule and the issue template migration (#5, #55, #57)

- Asked: finish #5 with CodeQL (advanced setup); let agents verify every PR checklist item except the last (#55); then make every issue, open and closed, follow the issue templates (#57).
- Agent got wrong:
  - On PR #54, left three checklist items it could have verified (CONTRIBUTING, PR guidelines, Code of Conduct) for the maintainer.
  - Wrote #55 in the plan style without reading the issue templates. The maintainer then noticed that none of the 49 issues used them. The templates also had no place for planned eval, chore, infra or security work, the phase trackers or the epic.
  - In the migration notes, said #46 was closed by PR #47; it was closed directly by commit `d35409e`.
  - The first converted #1 kept a `|---|---|` table row that fails MD060.
- Caught by: the maintainer's review of PR #54 and of the issue list; checking the closing event in #46's timeline; running markdownlint over the converted issue bodies.
- Verified: CodeQL runs on PRs and on `main` with 0 alerts. A converter wrote each issue into its template, with the judgment calls listed in a review file the maintainer approved; its content check found every original line in the new body. All 48 rewritten issues read back identical to their drafts, with labels, states and sub-issues unchanged. The re-planned issue dates read back identical to the dry run. `make lint test` passes.
- Lesson: read the repository's templates before writing an issue or PR, not only earlier examples; check a "closed by" claim against the issue timeline; lint generated Markdown before publishing it.

## 2026-11-25: Review of the architecture diagrams before merge (#48)

- Asked: review the branch, including the diagrams, and fix every issue before it merges, so no wrong content reaches `main`.
- Agent got wrong:
  - The PR #52 description, written without reading the diff, said the Mermaid blocks were kept; the branch replaces them with GIFs.
  - Four diagrams contradicted the design. Query showed one of the three abstention gates (§8.7) and implied unsupported sentences are dropped. Evaluation said every golden question runs in CI (CI runs the dev split and the smoke set, §12.5). Ingestion said everything is stored in PostgreSQL (page images go to object storage). Deployment left the verifier out of the LLM calls.
  - The first fix only added a note under the query diagram, which left the wrong images in place.
- Caught by: comparing the PR description with the diff, and each diagram's labels and captions with the design sections they illustrate; the maintainer rejected the note-only fix.
- Verified: the original generator scripts were gone, so a new generator parses the SVGs and rebuilds the frames; with no edits applied it re-renders all five original SVGs pixel-identical. The four corrected diagrams were rendered and every hold frame inspected; each GIF decodes frame by frame to its source render, loops forever and is 205 to 307 KB; all 193 MP4 frames decode at their planned times, with seven chapters, and the file is 446 KB (2 min 31 sec); the system context files are unchanged; the Mermaid sources and alt text match the new diagrams; no other file refers to the old wording; all five Mermaid sources render with mermaid-cli 12.2.0, and the three changed ones show the same flow as the new diagrams; `make lint test` passes.
- Lesson: write a PR description from the diff, not from memory; check a diagram against the design text it illustrates, not only against its own source; fix wrong content at the source instead of annotating around it; keep the tools that generate binary assets. The generator now lives outside the repository in `verity-rag-diagram-tools/`, next to the repository, with a README.

## 2026-11-17: Architecture walkthrough video (#48)

- Asked: make an MP4 from the maintainer's updated diagrams, with dark chapter titles and on-screen explanations; keep generation scripts outside the repository.
- Agent got wrong: the first export repeated static frames and exceeded the repository's 500 KB file limit; player controls also covered the bottom captions while paused.
- Caught by: checking the encoded file size and pausing the video in a browser before delivery.
- Verified: the final H.264 MP4 is 2 min 26 sec and below 500 KB; original 1360 × 760 diagram content is preserved with an 80-pixel margin below for player controls; all five chapters retain the GIF captions and timing; chapter metadata, full-file decoding, browser playback and seeking checked; source diagram hashes unchanged; repository lint and tests pass.
- Lesson: use variable frame timing for diagram videos, leave room for playback controls, and inspect frames decoded from the compressed MP4 rather than only the source images.

## 2026-11-17: Animated architecture diagrams (#48)

- Asked: add clearer dark-mode animated images of the five Mermaid diagrams; first beneath links to each original, then (the maintainer's later decision) replace the Mermaid blocks in the document with the animated GIFs and keep the Mermaid source as `.mmd` files in the diagrams directory.
- Agent got wrong: the first delivery put playback behind an HTML viewer's Play button, so the user could not see animation directly; an early deployment arrow also pointed to the provider instead of the API. In the rebuild, the GIF palette dropped small accent colors (a purple dot and a red badge came out the wrong color), step labels and a loop-back line overlapped other text, and the first GIF encoding was up to 1.3 MB against the 500 KB `check-added-large-files` limit.
- Caught by: the user's review of animation visibility; diagram source review and browser screenshots for arrow destinations; decoding frames from the finished GIFs instead of trusting the pre-palette renders; checking file sizes against the hook limit.
- Verified: each `.mmd` file is byte-identical to the Mermaid block in the last commit; no Mermaid block is left in the document; all relative links and image paths resolve; SVGs parse as XML; each GIF decodes to 33 to 45 frames, loops forever and is under 340 KB; markdownlint passes on the changed Markdown files.
- Lesson: deliver animation in the image itself when the expected artifact is an animated diagram; check arrow destinations as carefully as labels; reduce GIF palettes with the exact drawing colors included, and look at the decoded GIF.

## 2026-11-08: Scaffold the repository and tooling (#4)

- Asked: set up the `uv` project, ruff, mypy, pytest, pre-commit, the `Makefile`, Postgres in Docker and CI.
- Agent got wrong:
  - The `trailing-whitespace` hook removed two-space Markdown line breaks from `CONTRIBUTING.md` and `VERSIONING.md`.
  - The first `make lint` skipped ruff and mypy, because the new files weren't staged and pre-commit only sees tracked files.
- Caught by: reading the hook's diff before committing; the "(no files to check)" lines in the pre-commit output.
- Verified: both files restored; the hook now uses `--markdown-linebreak-ext=md`; `make lint` (10 checks on all files) and `make test` pass.
- Lesson: review every file a formatter changes; stage new files before running pre-commit on them.

## 2026-11-08: Project plan, docs and GitHub issues

- Asked: write the design, the GitHub issues and the community standards, then review the whole plan and keep it simple, with free plans only.
- Agent got wrong:
  - The first plan was too big: paid services (a paid LLM API and hosted embeddings), extra environments and too many issues.
  - Relative links in `.github/PULL_REQUEST_TEMPLATE.md` broke, because they resolve against `.github/`.
  - The command-line markdownlint showed line-length warnings that the editor didn't, because there was no shared config.
- Caught by: the maintainer's review; markdownlint; a link-check script.
- Verified: markdownlint reports 0 issues; all relative links and anchors resolve.
- Lesson: settle the budget and scope before designing; use one lint config for the editor, the CLI and CI; check links after moving files.
