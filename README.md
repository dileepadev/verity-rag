# Verity RAG

[![ci](https://github.com/dileepadev/verity-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/dileepadev/verity-rag/actions/workflows/ci.yml)
[![evals](https://github.com/dileepadev/verity-rag/actions/workflows/evals.yml/badge.svg)](https://github.com/dileepadev/verity-rag/actions/workflows/evals.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> Ask questions about long, messy official documents and get answers you can check, with citations that open the page they come from. When the documents don't answer the question, Verity RAG is built to say so.

Verity RAG isn't tied to one subject. The live demo and every result below use one set of documents, Sri Lanka's labour law: 64 Acts, ordinances and regulations. You can [use your own](#use-it-with-your-own-documents). The system runs on free plans only.

**Try it: [verity-rag-web.vercel.app](https://verity-rag-web.vercel.app).** The service sleeps when nobody uses it, so the first question after a quiet spell takes a minute or two. There is also a [two-minute video](https://github.com/dileepadev/verity-rag/releases/download/v1.0.1/verity-rag-demo.mp4) (MP4), and [a blog post](https://dileepa.dev/blog/2026-12-30-what-improved-my-rag-system) about what improved the results and what didn't.

![A question in the web app, the cited answer, and the page it comes from with the passage marked](docs/assets/demo-light.webp#gh-light-mode-only)
![A question in the web app, the cited answer, and the page it comes from with the passage marked, in dark mode](docs/assets/demo-dark.webp#gh-dark-mode-only)

## Results

Release [v1.0.0](https://github.com/dileepadev/verity-rag/releases/tag/v1.0.0), the pipeline behind the live app, on the **test split**: 45 questions that were never used for tuning ([report](evals/reports/2026-12-27-14648d5-serving-test.md)).

| Metric | Result | 95% interval | Target | Met |
| --- | --- | --- | --- | --- |
| Recall@10 | 0.914 | 0.823 to 0.986 | ≥ 0.90 | Yes |
| MRR@10 | 0.752 | 0.643 to 0.869 | ≥ 0.70 | Yes |
| Abstention recall | 0.800 | 0.500 to 1.000 | ≥ 0.85 | No |
| Answer correctness (uncalibrated judge) | 0.589 | 0.467 to 0.711 | ≥ 0.85 | No |
| False refusals | 0.171 | 0.054 to 0.297 | ≤ 0.10 | No |
| Latency p95 | 39 s | | ≤ 8 s | No |

With 45 questions the intervals are wide: abstention recall rests on 10 of them, so one answer moves it by 0.10. The latency is from [a run two days earlier](evals/reports/2026-12-25-b151efa-serving-test.md), because most of this run's answers came from the LLM cache. The earlier run asked its questions back to back, so it includes waits for the free plan's rate limits. Three questions asked one at a time in the live app took 4.4 to 5.7 s.

**The speed cost quality.** The release before, [v0.5.0](evals/reports/2026-12-23-49a488b-E8-gate1-test.md), answered the same questions with a large reranker that takes nearly two minutes on a CPU. This one uses a small reranker ([ADR-012](docs/adr/012-reranker-for-serving.md)):

| Metric | v0.5.0 | v1.0.0 |
| --- | --- | --- |
| Recall@10 | 0.960 | 0.914 |
| Answer correctness (uncalibrated judge) | 0.733 | 0.589 |
| Abstention recall | 0.900 | 0.800 |
| False refusals | 0.143 | 0.171 |
| Latency p95 | 117 s | 39 s |

Compared question by question, correctness fell by 0.14 (95% interval 0.03 to 0.26), which is more than chance explains. The prompts, the decline threshold and the index changed too, so the reranker may not be the only cause.

On the 105 dev questions, the same search scores lower: Recall@10 is 0.768 and MRR@10 0.523 ([report](evals/reports/2026-12-24-b4bf812-serving-dev-retrieval.md)).

![Answer correctness against tokens per question, by experiment](evals/ablations.svg)

## How it works

![Query pipeline: search, reranking, three checks that can decline, and an answer with page citations](docs/design/diagrams/query.gif)

1. Documents are parsed with their layout and split along their own structure: parts, sections and tables. Each piece keeps its page and position.
2. A question runs a vector search and a keyword search. The two lists are merged, and a cross-encoder reranks the best passages.
3. If the passages look too weak, the system declines before it calls the LLM.
4. Otherwise the LLM answers from those passages only, with a citation after every claim, or replies that they don't contain the answer.
5. A second, smaller model checks each sentence against the passage it cites. If too many fail, the answer is withdrawn.

Every request is traced. This is one question to the live app; reranking on a CPU takes more than half of the time:

![Timeline of one question that took 4.5 seconds: vector search 0.70 s, keyword search 0.10 s, reranking 2.45 s, the relevance check 0.07 s, writing the answer 0.50 s and checking each sentence 0.48 s](docs/assets/trace.svg)

The full design is in [docs/design.md](docs/design.md).

## Evaluation

- **Golden set:** 165 questions with evidence quotes from the law, 47 of which should be declined or corrected ([datasheet](evals/datasets/README.md), [on Hugging Face](https://huggingface.co/datasets/dileepadev/verity-rag-golden-set)). 116 are paraphrased from FAQ pages, most of them official.
- **One change at a time:** each experiment is a config file and a report ([ablation table](evals/ablations.md)).
- **Judge:** an LLM scores the answers, and it isn't calibrated. Two newer judge prompts were measured against labelled answers, and both miss the target of 0.70 for Cohen's κ: 0.65 and 0.67 for correctness ([v2](evals/judges/calibration/report_v2.md), [v3](evals/judges/calibration/report_v3_majority.md)). Use the scores to compare runs, not as absolute quality.
- **CI gate:** a PR that changes the pipeline is measured, and fails if a metric drops below its [limit](evals/thresholds.yaml).
- **When to decline:** the threshold comes from a sweep over the dev split ([curve](evals/reports/2026-12-20-a278921-E8-dev-retrieval-sweep.md)).

## What still goes wrong

25 of the 45 test answers weren't fully correct, according to the uncalibrated judge ([report](evals/reports/2026-12-27-14648d5-serving-test.md)):

- **It leaves something out:** 13 answers were right as far as they went, but missed a condition or a part.
- **It declines questions it could answer:** 6.
- **It gives a wrong answer:** 4. Open the citation before relying on an answer.
- **It answers a question the documents don't cover:** 2 of the 10 such questions.

The causes are studied on the dev questions only, in the [error analysis](docs/error-analysis.md).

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

`make ingest` lists any document it couldn't get and indexes the rest: see the [runbook](docs/runbook.md#add-a-source-or-replace-a-link-that-stopped-working).

## Use it with your own documents

The pipeline itself isn't about labour law. To change the subject:

1. **Documents:** list each PDF in [corpus/sources.yaml](corpus/sources.yaml), and add the site it comes from to `ingest.allowed_hosts` in [configs/default.yaml](configs/default.yaml).
2. **Prompts:** name your subject in the two that mention it, [system_v3.md](src/verity_rag/generation/prompts/system_v3.md) and [verify_v1.md](src/verity_rag/verification/prompts/verify_v1.md).
3. **Index:** run `make ingest E=serving`, then try some questions with `make ask`.
4. **Tests:** write questions with known answers ([labeling guide](docs/labeling-guide.md)) and measure them with `make eval`. Then use `make sweep` to choose when it should decline: the current threshold was tuned on labour law. If you change a local model in `configs/`, change its `revision` with it.
5. **Web app:** change the example questions in [ask.tsx](web/components/ask.tsx), the texts in [web/app](web/app), and the subject, the numbers and the contact address in [site.ts](web/lib/site.ts). The page wall and the ranking on the home page show one measured question from the demo, so replace or remove them ([page-wall.tsx](web/components/page-wall.tsx), [tiles.tsx](web/components/tiles.tsx)).

Documents are split at their headings and numbered sections, so clearly structured ones suit it best. OCR and keyword search are set up for English, and the [privacy filter](src/verity_rag/privacy.py) looks for Sri Lankan phone and ID numbers. Only the labour law demo has been measured, so expect to tune it for other documents.

## Search it from Claude or an IDE

The documents are also an [MCP](https://modelcontextprotocol.io) server with two tools: `search_regulations` finds passages for a question, and `get_passage` opens one with its document, pages and official link. It uses the same search as the live app and runs on your computer, so it needs the index (`make ingest E=serving`) but no Groq key. It can't change anything: its database connection only reads.

In Claude Code:

```bash
claude mcp add verity-rag -- uv run --directory [path to this repo] --env-file .env python -m verity_rag.mcp_server
```

In Claude Desktop, Cursor and most other clients, add this to the MCP settings file:

```json
{
  "mcpServers": {
    "verity-rag": {
      "command": "uv",
      "args": ["run", "--directory", "[path to this repo]", "--env-file", ".env", "python", "-m", "verity_rag.mcp_server"]
    }
  }
}
```

The first search takes about half a minute, because it loads the models. After that, a search takes about 5 seconds on a laptop CPU.

## Configuration and deployment

Models, prompts, limits and thresholds are in [configs/](configs/). The API runs on Google Cloud Run, the web app on Vercel, and the index is in Supabase. A merge to `main` deploys the API and the web app. The [runbook](docs/runbook.md) covers setup, deployment and incidents.

## Security and privacy

No accounts and no cookies. Questions are stored for 30 days with emails, phone numbers and ID numbers removed. They are sent to Groq to be answered. A set of 34 prompt-injection attacks runs with the eval gate; 3 of them still work and are listed as known gaps. See [docs/security.md](docs/security.md) and [docs/privacy.md](docs/privacy.md).

## Limitations

- It is not legal advice, and it knows only the documents in its index.
- The demo covers one area of law, in English only. Other documents haven't been tested.
- It has had no real users yet, so every number here comes from test questions, not from use.
- The free plan allows about 30 answers a day. After that it shows the matching passages without an answer.
- The service sleeps when nobody uses it, so the first question after a break takes a minute or two.
- The LLM judge isn't calibrated, so read the correctness scores as comparisons between runs.

## More

| | |
| --- | --- |
| [docs/write-up.md](docs/write-up.md) | What improved the retrieval and what didn't, measured one change at a time |
| [docs/design.md](docs/design.md) | The design, with its [decisions](docs/design/10-decisions-and-deliverables.md#25-architecture-decision-records) and [ADRs](docs/adr/) |
| [docs/engineering-standards.md](docs/engineering-standards.md) | Code, eval and security standards |
| [docs/build-log.md](docs/build-log.md) | How this was built with coding agents, including what they got wrong |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute. Report a wrong answer with the **Answer Quality** issue template |
| [SECURITY.md](SECURITY.md) | How to report a vulnerability |

Questions about the project: [contact@dileepa.dev](mailto:contact@dileepa.dev).

Released under the [MIT License](LICENSE). The laws are published by the Government of Sri Lanka; each source and its link is in [corpus/sources.yaml](corpus/sources.yaml).
