# Runbook

Operations for Verity RAG ([design §13](design/06-operations-and-cost.md#13-observability-and-operations)). The API, deployment and incident sections come with v1.0 (#31).

## Hosted eval index (Supabase)

The CI eval gate ([design §12.5](design/05-evaluation.md#125-ci-gating)) reads the index on the Supabase project `verity-rag` with the read-only role `verity_rag_eval`. Ingestion runs from your machine as the database owner.

- **Owner connection:** put the session pooler URL (IPv4) with the database password in `.env` as `HOSTED_DATABASE_URL`. CI never sees it.
- **Migrate and load the index:** `DATABASE_URL="$HOSTED_DATABASE_URL" make migrate ingest`. Ingestion re-embeds only the documents whose file, chunker or embedding model changed.
- **After merging an ingestion or chunking change:** run the same command from `main`, so the hosted index matches the default config again. Until then, the gate measures PRs against the old index.
- **Eval role password:** set once, as the owner: `ALTER ROLE verity_rag_eval WITH LOGIN PASSWORD '...'`. The Actions secret `EVAL_DATABASE_URL` holds the role's session pooler URL (`verity_rag_eval.[project-ref]` as the user name), and `GROQ_API_KEY` the provider key.
- **Data API:** keep it off in the project settings (Integrations, Data API). Verity RAG connects through Postgres only. Supabase grants its API roles `anon` and `authenticated` every privilege on new tables, so migration `0003` revokes them on the index tables as well.
- **Project paused:** Supabase pauses a free project after a week without activity, and the gate then fails to connect. Restore it from the Supabase dashboard and re-run the job.

## Eval gate budget

The smoke run answers 20 questions, about 90,000 generator tokens when nothing is cached, out of the generator's free 200,000 a day ([design §17](design/06-operations-and-cost.md#17-cost-model)). The generator also has a free limit of 100 requests a day. A gate run sends 20 for the smoke questions and 20 for the prompt-injection set, so two full gate runs a day is about the most that fits. Both limits count over a rolling 24 hours: used-up requests come back one at a time, about every 14 minutes. Local `make eval` runs share that budget. The LLM call cache only carries over between runs of the same PR, so re-runs of an unchanged PR are free.

## Add a source the fetcher can't download

documents.gov.lk, the Government Printer's site, drops the TLS connection for command-line clients, so the fetcher can't download its Acts. Such a source carries a `sha256` pin in `corpus/sources.yaml`, and the fetcher checks a copy you saved instead of downloading it.

1. Open the source's `url` in a browser and save the PDF as `data/raw/[id].pdf`, where `[id]` is the source's ID. If the URL no longer works, use the archived copy named in the comment above the entry.
2. For a new source, pin the file's hash: `sha256sum data/raw/[id].pdf`, then add the value as `sha256` to its entry.
3. Run `make ingest`. The fetcher checks the hash, moves the file to `data/raw/[sha256].pdf` and parses it. A file with another hash fails with both hashes in the ingestion report: compare it with the official PDF before you change the pin.

On a new machine, repeat step 1 for every pinned source before the first `make ingest`.

## Traces and the dashboard (Langfuse)

The API sends one OpenTelemetry trace per request ([design §8.11](design/03-components.md#811-observability-summary-details-in-13)) when these two variables are set, and none otherwise. The project's own keys are under **Settings → API keys** in Langfuse:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=https://cloud.langfuse.com/api/public/otel
OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer [secret key],langfuse-project-id=[project ID],x-langfuse-ingestion-version=4"
```

A request's root span is `verity_rag.request`. Its metadata has the fields below, and the `chat [model]` spans carry the model and its tokens. No span holds a question, an answer, a prompt or an error message; look the trace ID up in the `queries` table for the redacted question and answer.

Build the dashboard from these charts:

| Chart | Measure | Filter and grouping |
| --- | --- | --- |
| Latency | p50 and p95 latency | Name is `verity_rag.request` |
| Latency per stage | p95 latency | By observation name |
| Tokens per day per model | Sum of tokens, per day | Type is generation; by model |
| Abstention rate | Count | Name is `verity_rag.request`; by metadata `abstained` |
| Gates | Count | Metadata `abstained` is `true`; by metadata `gate` |
| Daily-limit hits | Count, per day | Metadata `daily_limit_reached` is `true` |

Ratings are in Postgres. The share of rated answers with a thumbs-up, per day:

```sql
SELECT f.created_at::date AS day, count(*) AS ratings, avg((f.rating = 1)::int) AS thumbs_up
FROM feedback f GROUP BY 1 ORDER BY 1;
```

To follow one answer, search for its trace ID in Langfuse, in the `queries` table or in the logs. The web app shows it under the answer.
