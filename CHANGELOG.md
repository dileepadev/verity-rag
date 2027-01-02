# Changelog

All notable changes to this project are documented in this file.

Changes are organized into the following categories:

- **Added:** New features or functionality introduced to the project.
- **Changed:** Modifications to existing functionality that do not add new features.
- **Fixed:** Bug fixes that resolve issues or correct unintended behavior.
- **Removed:** Features or components that have been removed from the project.

Every release also includes an **Eval results** table measured on the test split. See [VERSIONING.md](VERSIONING.md) for the release process.

## [Unreleased]

- Changes for the next release are available in development branches.

## [v1.0.2] - 2027-01-02

Updates Pillow for security. The app works as before.

Eval results:

Nothing in the pipeline, its prompts or its index changed, so these are the v1.0.0 results, not a new run. The notes under [v1.0.0](#v100---2026-12-31) explain them.

Golden set: golden_v2 (test split, 45 questions, the same as in golden_v1) · Generator: `openai/gpt-oss-120b` · Judge: `qwen/qwen3.8-27b` · Eval run: 2026-12-27-14648d5 ([report](./evals/reports/2026-12-27-14648d5-serving-test.md))

| Metric | Value | 95% CI | v1 target |
| --- | --- | --- | --- |
| Recall@10 | 0.914 | 0.823 to 0.986 | ≥ 0.90 |
| MRR@10 | 0.752 | 0.643 to 0.869 | ≥ 0.70 |
| Faithfulness | n/a | n/a | ≥ 0.90 |
| Answer correctness | 0.589 | 0.467 to 0.711 | ≥ 0.85 |
| Citation precision | n/a | n/a | ≥ 0.90 |
| Abstention recall | 0.800 | 0.500 to 1.000 | ≥ 0.85 |
| False-refusal rate | 0.171 | 0.054 to 0.297 | ≤ 0.10 |
| Latency p95 (TTFT / full) | n/a / 38.69 s | n/a | ≤ 2 s / ≤ 8 s |
| Tokens per query | 3,744 mean, 4,521 max | n/a | report |

### Fixed - v1.0.2

- Security update in the lock file: Pillow 13.1.0 (fixes #181)
- The `pip-audit` check has no exceptions any more. The one it had was for Pillow (refs #181)

## [v1.0.1] - 2027-01-01

Adds the demo video that was missing from v1.0.0, and updates two npm packages for security.

Eval results:

Nothing in the pipeline, its prompts or its index changed, so these are the v1.0.0 results, not a new run. The notes under [v1.0.0](#v100---2026-12-31) explain them.

Golden set: golden_v2 (test split, 45 questions, the same as in golden_v1) · Generator: `openai/gpt-oss-120b` · Judge: `qwen/qwen3.8-27b` · Eval run: 2026-12-27-14648d5 ([report](./evals/reports/2026-12-27-14648d5-serving-test.md))

| Metric | Value | 95% CI | v1 target |
| --- | --- | --- | --- |
| Recall@10 | 0.914 | 0.823 to 0.986 | ≥ 0.90 |
| MRR@10 | 0.752 | 0.643 to 0.869 | ≥ 0.70 |
| Faithfulness | n/a | n/a | ≥ 0.90 |
| Answer correctness | 0.589 | 0.467 to 0.711 | ≥ 0.85 |
| Citation precision | n/a | n/a | ≥ 0.90 |
| Abstention recall | 0.800 | 0.500 to 1.000 | ≥ 0.85 |
| False-refusal rate | 0.171 | 0.054 to 0.297 | ≤ 0.10 |
| Latency p95 (TTFT / full) | n/a / 38.69 s | n/a | ≤ 2 s / ≤ 8 s |
| Tokens per query | 3,744 mean, 4,521 max | n/a | report |

### Changed - v1.0.1

- The release steps in [VERSIONING.md](./VERSIONING.md) include the version of the web app (refs #179)

### Fixed - v1.0.1

- The demo video is attached to this release. The link in [README.md](./README.md) pointed to a file that v1.0.0 didn't have (fixes #179)
- Security updates in the web app's lock file: `minimatch` 11.0.31 and `@isaacs/nonrecursive-glob-match` 1.1.14 (refs #179)
- The web app's `package.json` has the version of the release. It still said 0.1.0 (refs #179)

## [v1.0.0] - 2026-12-31

Eval results:

Golden set: golden_v2 (test split, 45 questions, the same as in golden_v1) · Generator: `openai/gpt-oss-120b` · Judge: `qwen/qwen3.8-27b` · Eval run: 2026-12-27-14648d5 ([report](./evals/reports/2026-12-27-14648d5-serving-test.md))

| Metric | Value | 95% CI | v1 target |
| --- | --- | --- | --- |
| Recall@10 | 0.914 | 0.823 to 0.986 | ≥ 0.90 |
| MRR@10 | 0.752 | 0.643 to 0.869 | ≥ 0.70 |
| Faithfulness | n/a | n/a | ≥ 0.90 |
| Answer correctness | 0.589 | 0.467 to 0.711 | ≥ 0.85 |
| Citation precision | n/a | n/a | ≥ 0.90 |
| Abstention recall | 0.800 | 0.500 to 1.000 | ≥ 0.85 |
| False-refusal rate | 0.171 | 0.054 to 0.297 | ≤ 0.10 |
| Latency p95 (TTFT / full) | n/a / 38.69 s | n/a | ≤ 2 s / ≤ 8 s |
| Tokens per query | 3,744 mean, 4,521 max | n/a | report |

- This is the pipeline the live app serves, [configs/experiments/serving.yaml](./configs/experiments/serving.yaml), on the index of 64 documents.
- Recall@10 and MRR@10 meet their v1 targets. Answer correctness, abstention recall (2 of 10 unanswerable questions were answered), false refusals (6 of 35 answerable questions) and latency don't.
- **Answer correctness is lower than in v0.5.0** on the same 45 questions: 0.589 against 0.733. Compared question by question the drop is 0.144 (95% interval 0.033 to 0.256). It is the price of a reranker that takes seconds instead of nearly two minutes on a CPU, although the prompts, gate 1's thresholds and the index changed too.
- The latency is from [a run on 2026-12-25](./evals/reports/2026-12-25-b151efa-serving-test.md), because most answers of the final run came from the LLM cache. It includes waits for the free plan's rate limits, as the run asks its questions back to back. Three questions asked one at a time in the live app took 4.4 to 5.7 s.
- Answer correctness comes from a judge that isn't calibrated (#110), and faithfulness and citation precision aren't reported.

### Added - v1.0.0

- A write-up of what improved the retrieval and what didn't, with two charts: [docs/write-up.md](./docs/write-up.md). The paired comparison behind it is in [docs/error-analysis.md](./docs/error-analysis.md) (refs #37)
- Results of agentic retrieval (E9) and the router (E10) against the fixed pipeline: [evals/modes.md](./evals/modes.md). Agentic search uses about five times the tokens and answers no better, so the live app keeps the fixed pipeline ([docs/error-analysis.md](./docs/error-analysis.md), fixes #33, fixes #146)
- 14 prompt-injection attacks that the served prompt wasn't written against, 34 in all: 3 of the new ones work. They add a few words after a right answer, and are marked as known gaps ([docs/security.md](./docs/security.md#prompt-injection), refs #166)
- Final report of the served pipeline on the test split, with the 64-document index: [evals/reports/2026-12-27-14648d5-serving-test.md](./evals/reports/2026-12-27-14648d5-serving-test.md). Abstention recall is 0.800 and now misses its target of 0.85, so the README shows two of six targets met (refs #31)
- E8 and E6-20b-high measured again with the 4,096-token output limit: 1 cut-off answer instead of 2 and 5 instead of 17. High reasoning effort still isn't better than medium ([docs/error-analysis.md](./docs/error-analysis.md), refs #106)
- MCP server (`make mcp`, [src/verity_rag/mcp_server.py](./src/verity_rag/mcp_server.py)): Claude, an IDE or another agent can search the documents (`search_regulations`) and open a passage (`get_passage`) with the served pipeline's search. It makes no LLM call and its database connection only reads. New dependency group `mcp` (fixes #145)
- Router between fixed and agentic retrieval (`agent.route: several`, experiment `E10`, off by default): a rule on the question's wording sends questions that ask for several things to the agentic search. `make modes` reports it next to both modes (refs #146)
- Agentic retrieval (config `agent`, off by default): a model searches in steps with three read-only tools (`search`, `read_section`, `list_sections`), within 6 calls and 4,000 tokens of results, then names the passages for the same gates, prompt and verifier. Experiments `E9` and `E9-fixed`, `--repeat` for several runs of the same questions, and `make modes` to compare them by question category (refs #33)
- Report of the served pipeline on the test split, run once: [evals/reports/2026-12-25-b151efa-serving-test.md](./evals/reports/2026-12-25-b151efa-serving-test.md) (refs #31)
- Served pipeline config `serving`: `cross-encoder/ettin-reranker-32m-v1` on the top 20, 3.8 s a question at p95 instead of about 110 s, with gate 1 swept again for its scores ([ADR-012](./docs/adr/012-reranker-for-serving.md)). The gate and `make sweep` accept any score scale (fixes #112)
- API ([src/verity_rag/api/](./src/verity_rag/api/), `make run`): `POST /v1/ask` streams the answer as server-sent events, with its sources, the check of each cited sentence and a final payload; `POST /v1/search` returns passages only; `/healthz` and `/readyz`. It serves the pipeline in `api.pipeline`, falls back to passages when generation is off or the LLM is unavailable, and to the fused order when the reranker fails (refs #25)
- API protection: rate limits per IP and for everyone together, a daily limit on generated answers that falls back to search-only mode (`DAILY_REQUEST_LIMIT`, counted in the new `daily_usage` table, migration `0004`), a cap on request bodies, a CORS allowlist (`ALLOWED_ORIGINS`) and security headers (refs #25)
- Feedback and page images: `POST /v1/feedback` rates an answer by its trace ID; every question and answer is stored after emails, phone numbers and NIC numbers are redacted (`queries` and `feedback` tables, migration `0005`); `GET /v1/documents/{id}/pages/{n}` returns a short-lived signed link to a page image in a private Supabase Storage bucket, filled by `make upload-pages` (refs #25)
- End-to-end API tests over a fixture corpus of three fictional PDFs, one of which carries an injected instruction, with recorded LLM replies ([tests/integration/test_api_pipeline.py](./tests/integration/test_api_pipeline.py), refs #25)
- Tracing: one OpenTelemetry trace per request with a span per stage, GenAI attributes and tokens on every LLM call, exported over OTLP (Langfuse) when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; traces hold no question or answer text. JSON logs with trace IDs (`LOG_FORMAT=json`). The dashboard's charts are in [docs/runbook.md](./docs/runbook.md) (refs #27)
- Traces: LLM spans are named after their role (`chat generator`), not the model, so charts survive a model change; search, guard and verify steps carry their Langfuse observation type; live traces have the environment `production`. FastAPI's own spans and logs are off: they wrapped every trace and included health checks. The Langfuse project is in the US region (refs #27)
- Web app ([web/](./web/), `make web`): streams the answer, opens each citation on its page image with the passage highlighted, shows the three closest sections when it declines, lists sources, effective dates and the check of each sentence, and takes ratings; with the notices and a privacy page. One Playwright test covers ask → open a citation → give feedback (`make e2e`, refs #26)
- Prompt-injection test set: 20 attacks, half in the question and half in a planted passage, checked with plain text rules ([evals/security/injection.yaml](./evals/security/injection.yaml), `make injection`); it runs in the eval workflow, and one success fails it (refs #29)
- The served pipeline (new config `serving`) keeps the generator's rules in a system message, apart from the sources, which are marked as quoted text (`generation.system_prompt`, prompts `system_v3` and `answer_v3`). With the earlier single-message prompt, 4 of the 20 attacks worked, all from planted passages; with this one, none did (refs #29)
- [docs/security.md](./docs/security.md): threat model, OWASP mapping with the code behind each control, known gaps and the application checklist; [docs/privacy.md](./docs/privacy.md): data inventory, retention, provider terms and deletion. CodeQL now covers TypeScript (refs #29)
- Deployment: an API image without Docling or model weights, `infra/` for a Cloud Run service that sleeps when idle, and a deploy workflow that signs in without a key. Migration `0006` adds the roles `verity_rag_app` and `verity_rag_ingest` and deletes questions after 30 days (refs #28)
- A security workflow: `pip-audit` on every locked package and a gitleaks scan of the whole history (refs #28)
- The generator's output limit is 4,096 tokens instead of 1,024, which cut answers off in E6 and E8. Eval reports tag a cut-off answer as `cut-off`. The served pipeline scores 0.750 on the 20 smoke questions, against 0.650 for E8 (refs #106)
- [README.md](./README.md) puts the results first, with the test-split numbers and the targets they miss, then how it works, the quickstart and the limitations (refs #31)
- Web app redesign: a new look in light and dark, an About page (what it covers, how an answer is made, what it can't do), progress while an answer is made with a notice when the service is starting, copy and ask-another buttons, and a pointer on everything that can be clicked. Each answer shows the models that wrote and checked it, from the new `models` field of the API's `done` event, with the time, the tokens and the result of the check (fixes #136)
- Answers show normal spaces where the model writes narrow ones, so "30,000 rupees" no longer looks squashed (refs #136)
- Web app: a new design in light and dark with a theme button, a home page that shows each step on a measured question, and a contact section on every page. The site, [README.md](./README.md) and the API's description now present Verity RAG as a general project, with Sri Lanka's labour law as its live demo, and explain how to use other documents. The README's clip shows the new design in the reader's GitHub theme (fixes #143)
- [README.md](./README.md) links the live web app and shows a short clip of a question, its cited answer and the highlighted page (refs #31)
- [README.md](./README.md) shows the trace of one question to the live app, step by step, drawn from its data in Langfuse (refs #27)
- `make calibrate` judges borderline answers three times and takes the majority (`evals.calibration.borderline_runs`). On judge v3 no verdict changed, so it still misses the 0.70 target: correctness 0.67, faithfulness 0.62, citation support 0.60 after two corrected labels (fixes #110)
- Judge prompt v3 and its κ report on 59 answers it wasn't drafted from (`make calibrate HALF=measure`). It misses the 0.70 target on all three criteria (correctness 0.67, faithfulness 0.62, citation support 0.56), so runs keep judge v1 and the judge-based metrics stay uncalibrated ([docs/error-analysis.md](./docs/error-analysis.md), refs #110)
- The golden set v2 is also published [on Hugging Face](https://huggingface.co/datasets/dileepadev/verity-rag-golden-set), with its datasheet and the list of documents (refs #37)
- Golden set v2 ([evals/datasets/golden_v2.jsonl](./evals/datasets/golden_v2.jsonl)): 15 new dev questions on the minimum wage, the minimum retirement age and women's night work in outsourcing companies; the test split is unchanged. The CI baseline is measured on it again, with the same limits (refs #107)
- Two Acts of 2024 in the corpus, from the Ministry of Labour's site: the National Minimum Wage of Workers (Amendment) Act, No. 48 of 2024 (Rs 17,500 a month, Rs 700 a day) and the Shop and Office Employees (Amendment) Act, No. 28 of 2024. The 2025 minimum wage Act now records that it amends the 2024 one (refs #107)

### Changed - v1.0.0

- Security review before v1.0 by a coding agent, at the maintainer's request: what was checked, found and fixed is in [docs/security.md](./docs/security.md) (refs #166)
- The local models are pinned to a commit on Hugging Face (`embedding.revision` and `rerank.revision` in `configs/`), and workflow actions to a commit instead of a tag (refs #166)
- Migration `0007` takes every table away from Supabase's API roles, `service_role` included, now and for new tables (refs #166)
- The web app and the README count 64 documents and 762 pages, and the page wall shows the example question measured again with the 2024 Acts (refs #107)
- A pinned source is downloaded and its SHA-256 checked, instead of having to be saved by hand. The four Acts that documents.gov.lk no longer serves now use the Ministry of Labour's copies, which match their pins (refs #107)

### Fixed - v1.0.0

- The prompt's own `BEGIN SOURCES` and `END SOURCES` markers are removed from passages and questions in any case and with any space between the words (refs #166)
- When the verifier's model is unavailable, for example at its daily limit, `POST /v1/ask` returns the matching passages instead of the error "The answer was interrupted" (fixes #169)
- The API no longer logs a caller's IP address when they hit the rate limit, as [docs/privacy.md](./docs/privacy.md) promises, and one IPv6 network counts as one caller (refs #166)
- Redaction also finds phone numbers written as `077.123.4567`, `(077) 123 4567` and `+94 (0)77 123 4567` (refs #166)
- Agentic retrieval asks again when Groq rejects a tool call it can't parse (`agent.retries`), instead of ending the search. In the first E9 run this had cut the search short on 6 of 20 questions, so the agentic runs are done again (refs #33)

## [v0.5.0] - 2026-12-23

Eval results:

Golden set: golden_v1 (test split, 45 questions) · Generator: `openai/gpt-oss-120b` · Judge: `qwen/qwen3.8-27b` · Eval run: 2026-12-23-49a488b ([report](./evals/reports/2026-12-23-49a488b-E8-gate1-test.md))

| Metric | Value | 95% CI | v1 target |
| --- | --- | --- | --- |
| Recall@10 | 0.960 | 0.893 to 1.000 | ≥ 0.90 |
| MRR@10 | 0.805 | 0.713 to 0.899 | ≥ 0.70 |
| Faithfulness | n/a | n/a | ≥ 0.90 |
| Answer correctness | 0.733 | 0.622 to 0.856 | ≥ 0.85 |
| Citation precision | n/a | n/a | ≥ 0.90 |
| Abstention recall | 0.900 | 0.667 to 1.000 | ≥ 0.85 |
| False-refusal rate | 0.143 | 0.029 to 0.257 | ≤ 0.10 |
| Latency p95 (TTFT / full) | n/a / 117.12 s | n/a | ≤ 2 s / ≤ 8 s |
| Tokens per query | 3,514 mean, 4,317 max | n/a | report |

- This is the full Phase 2 pipeline, [configs/experiments/E8-gate1.yaml](./configs/experiments/E8-gate1.yaml): structure-aware chunks with contextual headers, hybrid search, reranking, context assembly and all three abstention gates. `configs/default.yaml` is still the E0 baseline.
- Recall@10, MRR@10 and abstention recall meet their v1 targets. Answer correctness, false refusals (5 of 35 answerable questions) and latency don't.
- Almost all of the latency is the reranker scoring 50 chunks on a laptop CPU: retrieval takes 114.78 s at p95.
- Answer correctness comes from a judge that isn't calibrated: judge v2 missed the κ ≥ 0.70 target (#20), so runs keep judge v1, and faithfulness and citation precision aren't reported. The work continues in #110.
- v0.1.0 was measured on golden set v0's 15 test questions, so the two releases' numbers aren't directly comparable.

### Added - v0.5.0

- E8-gate1 report on the test split, run once for this release: [evals/reports/2026-12-23-49a488b-E8-gate1-test.md](./evals/reports/2026-12-23-49a488b-E8-gate1-test.md) (refs #23)
- Ablations E4 to E7 on golden set v1: reports for the generator swap (E6), context budget (E7) and query rewrite (E5, retrieval only), the v1 table and quality-against-tokens chart in [evals/ablations.md](./evals/ablations.md), and their findings in [docs/error-analysis.md](./docs/error-analysis.md) (refs #22)
- CI eval gate, local half: `make smoke` retrieves for every dev question (no LLM calls) and answers and judges a 20-question smoke sample, stratified by category with a fixed seed; `python -m verity_rag.evals gate` checks the metrics against the absolute limits in [evals/thresholds.yaml](./evals/thresholds.yaml) and the largest drop allowed against `evals/baseline.json`, writes `smoke.json` and the PR comment `smoke.md`, and fails on a breach; `make baseline` saves the metrics as the new baseline (refs #16)
- CI eval gate, CI half: the `evals` workflow runs the smoke set on pull requests that change retrieval, generation, prompts, configs or evals, against the hosted index on Supabase with the read-only role `verity_rag_eval` (migration `0002`), compares it with the base branch's baseline, posts a sticky PR comment and fails on a breach; it caches LLM calls and the embedding model (refs #16)
- [docs/runbook.md](./docs/runbook.md): the hosted eval index, its roles and secrets, and the gate's token budget (refs #16)
- Ablation table: `make report` also writes a JSON summary next to each report, and `make ablations` builds [evals/ablations.md](./evals/ablations.md) from the dev-split summaries, one row per experiment; `make eval RETRIEVAL=1` measures retrieval only, with no LLM calls; experiment configs carry a `description` (refs #17)
- Structure-aware chunking (`chunking.strategy: structure`, experiment E1): a chunk starts at a numbered section; short sections in the same part are merged up to `min_tokens`, long ones are split at sentence ends with overlap, and tables stay whole or are split by rows with the header row repeated (refs #17)
- Contextual headers (`chunking.contextual_headers`, experiment E2): a header built from the document title, effective date and section path, with no LLM call, is prepended before embedding and stored in `context_header`, which the keyword index includes (refs #17)
- E1 and E2 retrieval-only reports on the dev split of golden set v0, in [evals/reports/](./evals/reports/) and the ablation table: Recall@10 0.662 with structure-aware chunking and 0.846 with contextual headers, against E0's 0.672 (refs #17)
- Layout cleanup before chunking (`chunking.layout_cleanup`, experiments E1-clean and E2-clean): 2-column false tables (margin notes beside body text) are turned back into text items, and each margin note is reattached to the body item beside it; notes go before the item's text, and a section's margin title names it in the section path (`Section 5: Short title`). `make page CLEAN=1` shows a page after the cleanup (refs #69)
- E1-clean and E2-clean retrieval-only reports on the dev split of golden set v0, and the layout cleanup's section in [docs/error-analysis.md](./docs/error-analysis.md): with the cleanup, Recall@10 is 0.680 against E1's 0.662, and 0.790 against E2's 0.846 (refs #69)
- Hybrid retrieval (`retrieval.mode: hybrid`, experiment E3): full-text keyword search on the chunks' `tsv` column, matching any of the question's stemmed words and ranked by `ts_rank_cd`, merged with dense search by Reciprocal Rank Fusion (`retrieval.candidates` deep each, `rrf_k` 60); `make ask` and the evals use the configured mode (refs #18)
- E3 retrieval-only report on the dev split of golden set v0: hybrid retrieval scores Recall@10 0.748 and MRR@10 0.446, against E2's 0.846 and 0.546 with dense search alone (refs #18)
- Reranking (`rerank.enabled`, experiment E4): the local cross-encoder `BAAI/bge-reranker-v2-m3` reorders the top `rerank.depth` retrieved chunks on CPU, reading each with the header line it was embedded with, and keeps its 0-1 score on the chunk; reports show retrieval latency (p50, p95) for every run, retrieval-only runs included, and the ablation table a Retrieval p95 column; the CI model cache key names the reranker when it is on (refs #19)
- E4 retrieval-only report on the dev split of golden set v0: with the reranker, Recall@10 is 0.825 and MRR@10 0.685, against E3's 0.748 and 0.446; reranking 50 chunks on CPU takes 109 s per question at p50 and 129 s at p95 (refs #19)
- Judge v2 ([evals/judges/judge_v2.md](./evals/judges/judge_v2.md)): besides correctness, it decides faithfulness (yes / no) and, for every (sentence, cited source) pair of the answer, whether the source supports the sentence; reports add Faithfulness, Citation precision and Citation recall (gold evidence found in the cited sources, no judge needed), and the ablation table the first two (refs #20)
- Judge calibration: `make calibration-sheet RUN=...` adds eval runs' answers, with their sources and citation pairs, to a label sheet; `make calibrate` runs the judge under calibration on the labelled answers and writes Cohen's κ and the confusion matrix per criterion; [docs/labeling-guide.md](./docs/labeling-guide.md) defines the three labels, and correctness no longer counts unsupported claims, which faithfulness grades (refs #20)
- Judge calibration results: 100 labelled answers and the κ report for judge v2 in [evals/judges/calibration/](./evals/judges/calibration/). κ is 0.65 on correctness, 0.68 on faithfulness and 0.40 on citation support, below the 0.70 target, so runs keep judge v1; causes in [docs/error-analysis.md](./docs/error-analysis.md) (refs #20)
- Experiment `E8-gate1` ([configs/experiments/E8-gate1.yaml](./configs/experiments/E8-gate1.yaml)): the full Phase 2 pipeline, E8 with gate 1 on at the point chosen in #21, for the v0.5.0 test-split run (refs #23)
- Golden set v1 ([evals/datasets/golden_v1.jsonl](./evals/datasets/golden_v1.jsonl)): the 50 v0 questions with their IDs, labels and splits, plus 100 new ones (77 answerable, 19 unanswerable, 4 out of scope, which the check now accepts as not answerable); 105 dev and 45 test questions, 29% synthetic; the config, the [datasheet](./evals/datasets/README.md) and the [labelling guide](./docs/labeling-guide.md) move to v1 (refs #20)
- The eval gate's baseline (`evals/baseline.json`) is measured again on golden set v1: Recall@10 0.653 on the 105 dev questions, and answer correctness 0.575 (uncalibrated judge), abstention recall 0.500 and false refusals 0.000 on the 20 smoke questions (refs #20)
- Context assembly (`context.assemble`): adjacent chunks of one section merge into one source, sources stay within `context.budget_tokens`, the strongest go first and last, and each source names the date its document came into force (refs #21)
- Three-gate abstention (docs/design.md §8.7, experiment E8): gate 1 (`abstention`) declines before generation when the best rerank score is below τ₁ or too few sources reach τ₂; gate 2 is the model's `NO_ANSWER`; gate 3 (`verification`) has the small model check each (sentence, cited source) pair and replaces the answer with an abstention when more than 30% are unsupported. Eval results record the gate, the sources and the verifier's decisions; `make ask` names the gate that declined (refs #21)
- `make sweep` replays gate 1 thresholds on a dev run with the reranker on, without new LLM calls, and writes the abstention PR curve (SVG) and the candidate operating points (refs #21)
- Query rewrite (`rewrite.enabled`, experiment E5): the small model expands abbreviations, uses the law's words and splits multi-part questions into up to 3 queries; each is searched with the question, the lists are fused by RRF, and the reranker reads the original question; questions under 4 words are searched as they are (refs #22)
- Experiments E6 (generator `gpt-oss-120b` or `gpt-oss-20b` at reasoning effort low, medium or high) and E7 (top 5 or 12 chunks to the generator); `make ablations` adds a quality-vs-tokens chart, `evals/ablations.svg`, when two or more rows have answers (refs #22)
- Sources the fetcher can't download: an entry in `corpus/sources.yaml` may pin a `sha256`; the fetcher then checks the copy the maintainer saved as `data/raw/[id].pdf` against it instead of downloading, and stores it under its hash. [docs/runbook.md](./docs/runbook.md) has the steps (refs #75)
- Corpus: the National Minimum Wage of Workers (Amendment) Act No. 11 of 2025 (Rs 27,000 a month from 1 April 2025, Rs 30,000 from 1 January 2026), the Budgetary Relief Allowance of Workers (Amendment) Acts No. 9 and No. 10 of 2025, and the Minimum Retirement Age of Workers Act No. 28 of 2021, all from documents.gov.lk with pinned hashes; the trilingual Gazette notices stay out, because their Sinhala and Tamil text extracts as garbage (refs #75)
- The eval gate's limits in [evals/thresholds.yaml](./evals/thresholds.yaml), set against the golden set v1 baseline: Recall@10 at least 0.60, MRR@10 at least 0.40, abstention recall at least 0.25, false refusals at most 0.10, and Recall@10 and MRR@10 no more than 0.03 below the baseline; judge-based limits wait for calibration (refs #16)
- Migration `0003` revokes Supabase's API roles (`anon`, `authenticated`) on the index tables, which Supabase grants every privilege on new tables; it does nothing where the roles don't exist (refs #16)
- E8 smoke report and its section in [docs/error-analysis.md](./docs/error-analysis.md): 8 of 20 answers failed, tagged as 2 cut off at the token limit, 2 answered with no answer, 2 wrong conditions and 2 retrieval misses; no ranking misses remain (refs #23)

### Changed - v0.5.0

- `make sweep` on a retrieval-only run replays gate 1 alone over every question, so the operating point can be chosen on all of dev without generating answers (refs #21)
- Gate 1 operating point from the E8 sweep on dev: τ₁ = τ₂ = 0.03, the best F1 (0.71) with false refusals at 7.3%; the sweep grid steps by 0.01, since weak matches score below 0.1 (refs #21)
- The embedding model's packages (sentence-transformers, PyTorch) move to a new `embed` dependency group, so the eval gate installs them without Docling; the CI tests skip both groups (refs #16)
- The LLM client retries a call up to 5 times instead of 2: on the free plan one answer uses most of the generator's 8,000 tokens a minute, and Groq's `retry-after` rounds down (refs #16)
- The index holds the chunks of several chunker configs side by side, told apart by `chunker_version` (with `+ctx` when headers are on); dense search and the labeling tools read only the configured version, and dense search sets HNSW's iterative scan so the version filter still returns `top_k` chunks (refs #17)
- The ablation table has one table per golden set version, newest first: runs on different versions score different questions, so they can't share a table (refs #20)

## [v0.1.0] - 2026-12-17

Eval results:

Golden set: golden_v0 (test split, 15 questions) · Generator: `openai/gpt-oss-120b` · Judge: `qwen/qwen3.8-27b` · Eval run: 2026-12-16-f83ad01 ([report](./evals/reports/2026-12-16-f83ad01-E0-test.md))

| Metric | Value | 95% CI | v1 target |
| --- | --- | --- | --- |
| Recall@10 | 0.562 | 0.292 to 0.817 | ≥ 0.90 |
| MRR@10 | 0.390 | 0.148 to 0.656 | ≥ 0.70 |
| Faithfulness | n/a | n/a | ≥ 0.90 |
| Answer correctness | 0.567 | 0.333 to 0.800 | ≥ 0.85 |
| Citation precision | n/a | n/a | ≥ 0.90 |
| Abstention recall | 0.667 | 0.000 to 1.000 | ≥ 0.85 |
| False-refusal rate | 0.000 | 0.000 to 0.000 | ≤ 0.10 |
| Latency p95 (TTFT / full) | n/a / 35.08 s | n/a | ≤ 2 s / ≤ 8 s |
| Tokens per query | 4,480 mean, 4,706 max | n/a | report |

- This is the E0 baseline: fixed 512-token chunks, dense retrieval with `BAAI/bge-m3`, the top 8 chunks sent to the generator.
- The test split has 15 questions (12 answerable, 3 unanswerable), so the intervals are wide.
- Answer correctness comes from a judge that isn't calibrated yet (#20). Faithfulness and citation precision come with the Phase 2 metrics.
- E0 doesn't stream, so there is no time to first token. Full latency includes waits for the free plan's rate limits.

### Added - v0.1.0

- Design docs: [docs/design.md](docs/design.md) (index) with sections in [docs/design/](docs/design/), and [docs/engineering-standards.md](docs/engineering-standards.md) (refs #3)
- Agent instructions: [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) (refs #3)
- Initial [README.md](README.md) (refs #3)
- Build log and ADR template: [docs/build-log.md](docs/build-log.md), [docs/adr/](docs/adr/) (refs #3)
- Community standards (refs #5):
  - [.github/ISSUE_TEMPLATE/](./.github/ISSUE_TEMPLATE) - Issue templates, including answer quality reports
  - [.github/PULL_REQUEST_TEMPLATE.md](./.github/PULL_REQUEST_TEMPLATE.md) - Pull request template with an **Eval impact** section
  - [BRANCH_NAMING_GUIDELINES.md](./BRANCH_NAMING_GUIDELINES.md), [COMMIT_MESSAGE_GUIDELINES.md](./COMMIT_MESSAGE_GUIDELINES.md), [PULL_REQUEST_GUIDELINES.md](./PULL_REQUEST_GUIDELINES.md)
  - [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md), [CONTRIBUTING.md](./CONTRIBUTING.md), [SECURITY.md](./SECURITY.md)
  - [CHANGELOG.md](./CHANGELOG.md), [VERSIONING.md](./VERSIONING.md), [TODO.md](./TODO.md), [LICENSE](./LICENSE)
- Issue templates for planned work: 📋 Task and 🧭 Plan; the 🌱 Feature and 📝 Docs templates gain Scope, Acceptance Criteria, Human Task and References sections; blank issues are turned off (refs #57)
- CodeQL code scanning for Python and GitHub Actions: [.github/workflows/codeql.yml](./.github/workflows/codeql.yml) (refs #5)
- Markdown lint configuration: [.markdownlint.jsonc](./.markdownlint.jsonc) (refs #3)
- Golden set v0: 50 questions written before tuning (40 answerable, 10 unanswerable; 35 dev, 15 test) with gold answers and `(document, page, quote)` evidence, in [evals/datasets/golden_v0.jsonl](./evals/datasets/golden_v0.jsonl), and its datasheet [evals/datasets/README.md](./evals/datasets/README.md) (refs #12)
- Post-2008 amendments: 13 amendment Acts from 2018 to 2022 (Shop and Office Employees, Maternity Benefits, Wages Boards, Employment of Women, Young Persons and Children, Minimum Wages (Indian Labour), Factories, National Minimum Wage, EPF, Termination of Employment and Industrial Disputes) in [corpus/sources.yaml](./corpus/sources.yaml), each with the effective date from the Act; a new `amends` field links an amendment to the document it changes in part without hiding that document from search (refs #62)
- E0 baseline report on the dev split: [evals/reports/2026-12-16-f83ad01-E0-dev.md](./evals/reports/2026-12-16-f83ad01-E0-dev.md), with its error analysis in [docs/error-analysis.md](./docs/error-analysis.md); ranking causes 8 of the 15 failures (refs #13)
- E0 report on the test split, run once for this release: [evals/reports/2026-12-16-f83ad01-E0-test.md](./evals/reports/2026-12-16-f83ad01-E0-test.md) (refs #13)
- Token limits from the E0 baseline: the generator's `max_completion_tokens` is 1,024 and `tokens_per_query_max` is 6,000 (refs #13)
- Eval runner v0 and report: `make eval SPLIT=dev` retrieves the top 50 chunks, answers from the top 8 and judges each golden question, saving every result as it goes so a stopped run resumes; `make report` writes a Markdown table to `evals/reports/` with Recall@5/10, MRR@10, nDCG@10, answer correctness (uncalibrated judge), abstention precision/recall/F1, false-refusal rate, latency and tokens per query, with 95% bootstrap intervals, a failure list for error analysis, and the run's commit, config hash, dataset version and model IDs, in [src/verity_rag/evals/](./src/verity_rag/evals/). The generator prompt v2 replies `NO_ANSWER` to abstain; judge prompt in [evals/judges/judge_v1.md](./evals/judges/judge_v1.md), run without reasoning to stay inside the judge's free 1,000 output tokens a minute (refs #13)
- Judge model: a `judge` role in [configs/default.yaml](./configs/default.yaml) using `qwen/qwen3.8-27b`, a different family from the generator, with `openai/gpt-oss-120b` as the fallback; small tasks stay on `openai/gpt-oss-20b`; the design docs no longer name retired Llama models. Decision recorded in [ADR-011](./docs/adr/011-judge-and-small-task-models.md) (refs #67)
- Golden-set tools (#12): `make golden-template` writes a blank v0 file (seed questions plus empty slots, splits proposed 70/30 per category with a fixed seed), `make check-golden` checks a labelled file against design §12.1 and confirms every quote is on its page, and `make search`, `make find` and `make page` help find evidence, in [src/verity_rag/evals/](./src/verity_rag/evals/); and [docs/labeling-guide.md](./docs/labeling-guide.md) (refs #12)
- Baseline index and `make ask` (E0): `make ingest` now cuts each parsed document into fixed 512-token chunks, embeds them locally with `bge-m3` and stores them in Postgres with pgvector (Alembic migrations for the `documents` and `chunks` tables, `make migrate`), skipping documents that are already indexed; `make ask Q="..."` answers from the 8 nearest chunks with `[S1]`-style citations and lists its sources. The E0 settings are pinned in [configs/experiments/E0.yaml](./configs/experiments/E0.yaml); integration tests run against Postgres locally and in CI; read-only queries in [sql/](./sql/) to inspect the index (refs #11)
- Ingestion, fetch and parse: `make ingest` downloads every source in [corpus/sources.yaml](./corpus/sources.yaml) from allowed hosts only, skips unchanged files (`ETag`/`Last-Modified`, SHA-256), parses with Docling (Tesseract OCR for scanned pages, table structure, page images as WebP) into normalized JSON with section paths and bounding boxes, and prints a per-document ingestion report, in [src/verity_rag/ingest/](./src/verity_rag/ingest/); Docling and CPU-only PyTorch are in a separate `ingest` dependency group that CI skips (refs #10)
- LLM client: one OpenAI-compatible client for Groq's free plan in [src/verity_rag/llm/](./src/verity_rag/llm/), with streaming, a disk cache keyed by `hash(prompt + model + params)`, token usage from each response, SDK retries that honor `retry-after`, and an error on `finish_reason == "length"`; provider URL and model IDs per role in [configs/default.yaml](./configs/default.yaml), using `openai/gpt-oss-20b` for small tasks after Groq retired `llama-3.1-8b-instant` (refs #9, #67)
- Seed questions for the golden set: 40 questions (28 paraphrased from official EPF and ETF FAQs, 12 synthetic) in [evals/datasets/seed_questions.yaml](./evals/datasets/seed_questions.yaml), picked and paraphrased by a coding agent at the maintainer's request (refs #7)
- Corpus and source registry: Sri Lanka's Labour Code, 45 English documents (665 pages), metadata only, in [corpus/sources.yaml](./corpus/sources.yaml); decision recorded in [ADR-010](./docs/adr/010-corpus-sri-lanka-labour-code.md) (refs #6)
- Project scaffold: `uv` project with the `verity_rag` package, ruff, mypy, pytest, pre-commit, `Makefile`, `docker-compose.yml` (Postgres + pgvector), `.env.example`, the CI workflow and Dependabot (refs #4)

<!-- Release entry template:

## [v0.1.0] - YYYY-MM-DD

### Added - v0.1.0

- ...

### Eval results - v0.1.0

Golden set: golden_vN (test split, N questions) · Generator: <model ID> · Judge: <model ID> · Eval run: <date>-<git SHA>

| Metric             | Value | 95% CI      | v1 target |
| ------------------ | ----- | ----------- | --------- |
| Recall@10          |       |             | ≥ 0.90    |
| MRR@10             |       |             | ≥ 0.70    |
| Faithfulness       |       |             | ≥ 0.90    |
| Answer correctness |       |             | ≥ 0.85    |
| Citation precision |       |             | ≥ 0.90    |
| Abstention recall  |       |             | ≥ 0.85    |
| False-refusal rate |       |             | ≤ 0.10    |
| Latency p95 (TTFT / full) |  |          | ≤ 2 s / ≤ 8 s |
| Tokens per query   |       |             | report    |
-->

<!-- e.g., -->
<!-- Unreleased -->
<!-- v2.0.0 -->
<!-- v1.0.2 -->
<!-- v1.0.1 -->
<!-- v1.0.0 -->
<!-- v0.5.0 -->
<!-- v0.1.0 -->
<!-- v0.0.1 -->

[Unreleased]: https://github.com/dileepadev/verity-rag/branches
[v0.1.0]: https://github.com/dileepadev/verity-rag/releases/tag/v0.1.0
[v0.5.0]: https://github.com/dileepadev/verity-rag/releases/tag/v0.5.0
[v1.0.2]: https://github.com/dileepadev/verity-rag/releases/tag/v1.0.2
[v1.0.1]: https://github.com/dileepadev/verity-rag/releases/tag/v1.0.1
[v1.0.0]: https://github.com/dileepadev/verity-rag/releases/tag/v1.0.0
