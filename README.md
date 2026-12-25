# Verity RAG

[![ci](https://github.com/dileepadev/verity-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/dileepadev/verity-rag/actions/workflows/ci.yml)
[![evals](https://github.com/dileepadev/verity-rag/actions/workflows/evals.yml/badge.svg)](https://github.com/dileepadev/verity-rag/actions/workflows/evals.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> Ask questions about long, messy official documents and get answers you can check. Every claim cites a page. When the documents don't answer the question, Verity RAG says so.

Verity RAG isn't tied to one subject. The live demo and every result below use one set of documents, Sri Lanka's labour law: 62 Acts, ordinances and regulations. You can [use your own](#use-it-with-your-own-documents). The system runs on free plans only.

**Try it: [verity-rag-web.vercel.app](https://verity-rag-web.vercel.app).** The service sleeps when nobody uses it, so the first question after a quiet spell takes a minute or two.

![A question in the web app, the cited answer, and the page it comes from with the passage marked](docs/assets/demo-light.webp#gh-light-mode-only)
![A question in the web app, the cited answer, and the page it comes from with the passage marked, in dark mode](docs/assets/demo-dark.webp#gh-dark-mode-only)

## Results

Release [v0.5.0](https://github.com/dileepadev/verity-rag/releases/tag/v0.5.0) on the **test split**: 45 questions that were never used for tuning ([report](evals/reports/2026-12-23-49a488b-E8-gate1-test.md)).

| Metric | Result | 95% interval | Target | Met |
| --- | --- | --- | --- | --- |
| Recall@10 | 0.960 | 0.893 to 1.000 | ≥ 0.90 | Yes |
| MRR@10 | 0.805 | 0.713 to 0.899 | ≥ 0.70 | Yes |
| Abstention recall | 0.900 | 0.667 to 1.000 | ≥ 0.85 | Yes |
| Answer correctness (uncalibrated judge) | 0.733 | 0.622 to 0.856 | ≥ 0.85 | No |
| False refusals | 0.143 | 0.029 to 0.257 | ≤ 0.10 | No |
| Latency p95 | 117 s | | ≤ 8 s | No |

With 45 questions the intervals are wide.

That release reranks with a large model that takes nearly two minutes on a CPU. The API uses a small one instead ([ADR-012](docs/adr/012-reranker-for-serving.md)), which trades quality for speed. On the dev split, search is measured on 105 questions and answers on 20:

| Metric | API pipeline | Target | Met |
| --- | --- | --- | --- |
| Recall@10 | 0.768 | ≥ 0.90 | No |
| MRR@10 | 0.523 | ≥ 0.70 | No |
| Answer correctness (uncalibrated judge) | 0.750 | ≥ 0.85 | No |
| False refusals | 0.125 | ≤ 0.10 | No |
| Search and reranking, p95 | 3.8 s | | |

These two tables use different questions, so don't compare them line by line. The API pipeline hasn't been measured on the test split. Reports: [search](evals/reports/2026-12-24-b4bf812-serving-dev-retrieval.md), [answers](evals/reports/2026-12-24-0e7ddbf-serving-smoke.md).

![Answer correctness against tokens per question, by experiment](evals/ablations.svg)

## How it works

![Query pipeline: search, reranking, three checks that can decline, and an answer with page citations](docs/design/diagrams/query.gif)

1. Documents are parsed with their layout and split along their own structure: parts, sections and tables. Each piece keeps its page and position.
2. A question runs a vector search and a keyword search. The two lists are merged, and a cross-encoder reranks the best passages.
3. If the passages look too weak, the system declines before it calls the LLM.
4. Otherwise the LLM answers from those passages only, with a citation after every claim, or replies that they don't contain the answer.
5. A second, smaller model checks each sentence against the passage it cites. If too many fail, the answer is withdrawn.

The full design is in [docs/design.md](docs/design.md).

## Evaluation

- **Golden set:** 150 questions with evidence quotes from the law, 45 of which should be declined or corrected ([datasheet](evals/datasets/README.md)). 106 are paraphrased from official FAQs.
- **One change at a time:** each experiment is a config file and a report ([ablation table](evals/ablations.md)).
- **Judge:** an LLM scores the answers, and it isn't calibrated. Two newer judge prompts were measured against labelled answers, and both miss the target of 0.70 for Cohen's κ: 0.65 and 0.67 for correctness ([v2](evals/judges/calibration/report_v2.md), [v3](evals/judges/calibration/report_v3.md)). Use the scores to compare runs, not as absolute quality.
- **CI gate:** a PR that changes the pipeline is measured, and fails if a metric drops below its [limit](evals/thresholds.yaml).
- **When to decline:** the threshold comes from a sweep over the dev split ([curve](evals/reports/2026-12-20-a278921-E8-dev-retrieval-sweep.md)).

## What still goes wrong

- **It declines questions it could answer:** 5 of the 15 failures on the test split ([report](evals/reports/2026-12-23-49a488b-E8-gate1-test.md)).
- **It gets a condition wrong or leaves it out:** 2 of the 8 failures in the first full-pipeline run ([error analysis](docs/error-analysis.md)).
- **Answers were cut off at the output limit:** 2 more of those 8. The limit is now four times higher, and none of the API pipeline's 20 answers was cut off.

## Quickstart

Needs Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, Node 24 for the web app, and a free [Groq](https://console.groq.com) key.

```bash
cp .env.example .env      # add GROQ_API_KEY
make setup up migrate
make ingest E=serving     # slow the first time: it downloads, parses and embeds the corpus
make ask E=serving Q="How many days of annual leave does an employee get?"
make run                  # the API on http://localhost:8000, documentation at /docs
make web                  # the web app on http://localhost:3000, in a second terminal
```

The Government Printer's site refuses downloads by a script, so four Acts have to be saved by hand: see the [runbook](docs/runbook.md#add-a-source-the-fetcher-cant-download). `make ingest` lists any it couldn't get and indexes the rest.

## Use it with your own documents

The pipeline itself isn't about labour law. To change the subject:

1. **Documents:** list each PDF in [corpus/sources.yaml](corpus/sources.yaml), and add the site it comes from to `ingest.allowed_hosts` in [configs/default.yaml](configs/default.yaml).
2. **Prompts:** name your subject in the two that mention it, [system_v3.md](src/verity_rag/generation/prompts/system_v3.md) and [verify_v1.md](src/verity_rag/verification/prompts/verify_v1.md).
3. **Index:** run `make ingest E=serving`, then try some questions with `make ask`.
4. **Tests:** write questions with known answers ([labeling guide](docs/labeling-guide.md)) and measure them with `make eval`. Then use `make sweep` to choose when it should decline: the current threshold was tuned on labour law.
5. **Web app:** change the example questions in [ask.tsx](web/components/ask.tsx), the texts in [web/app](web/app), and the subject, the numbers and the contact address in [site.ts](web/lib/site.ts). The page wall and the ranking on the home page show one measured question from the demo, so replace or remove them ([page-wall.tsx](web/components/page-wall.tsx), [tiles.tsx](web/components/tiles.tsx)).

Documents are split at their headings and numbered sections, so clearly structured ones suit it best. OCR and keyword search are set up for English, and the [privacy filter](src/verity_rag/privacy.py) looks for Sri Lankan phone and ID numbers. Only the labour law demo has been measured, so expect to tune it for other documents.

## Configuration and deployment

Models, prompts, limits and thresholds are in [configs/](configs/). The API runs on Google Cloud Run, the web app on Vercel, and the index is in Supabase. A merge to `main` deploys the API and the web app. The [runbook](docs/runbook.md) covers setup, deployment and incidents.

## Security and privacy

No accounts and no cookies. Questions are stored for 30 days with emails, phone numbers and ID numbers removed. They are sent to Groq to be answered. A set of 20 prompt-injection attacks runs with the eval gate. See [docs/security.md](docs/security.md) and [docs/privacy.md](docs/privacy.md).

## Limitations

- It is not legal advice, and it knows only the documents in its index.
- The demo covers one area of law, in English only. Other documents haven't been tested.
- The free plan allows about 30 answers a day. After that it shows the matching passages without an answer.
- The service sleeps when nobody uses it, so the first question after a break takes a minute or two.
- The LLM judge isn't calibrated, so read the correctness scores as comparisons between runs.

## More

| | |
| --- | --- |
| [docs/design.md](docs/design.md) | The design, with its [decisions](docs/design/10-decisions-and-deliverables.md#25-architecture-decision-records) and [ADRs](docs/adr/) |
| [docs/engineering-standards.md](docs/engineering-standards.md) | Code, eval and security standards |
| [docs/build-log.md](docs/build-log.md) | How this was built with coding agents, including what they got wrong |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute. Report a wrong answer with the **Answer Quality** issue template |
| [SECURITY.md](SECURITY.md) | How to report a vulnerability |

Questions about the project: [contact@dileepa.dev](mailto:contact@dileepa.dev).

Released under the [MIT License](LICENSE). The laws are published by the Government of Sri Lanka; each source and its link is in [corpus/sources.yaml](corpus/sources.yaml).
