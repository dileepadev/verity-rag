# Runbook

Operations for Verity RAG ([design §13](design/06-operations-and-cost.md#13-observability-and-operations)). The API, deployment and incident sections come with v1.0 (#31).

## Hosted eval index (Supabase)

The CI eval gate ([design §12.5](design/05-evaluation.md#125-ci-gating)) reads the index on the Supabase project `verity-rag` with the read-only role `verity_rag_eval`. Ingestion runs from your machine as the database owner.

- **Owner connection:** put the session pooler URL (IPv4) with the database password in `.env` as `HOSTED_DATABASE_URL`. CI never sees it.
- **Migrate and load the index:** `DATABASE_URL="$HOSTED_DATABASE_URL" make migrate ingest`. Ingestion re-embeds only the documents whose file, chunker or embedding model changed.
- **After merging an ingestion or chunking change:** run the same command from `main`, so the hosted index matches the default config again. Until then, the gate measures PRs against the old index.
- **Eval role password:** set once, as the owner: `ALTER ROLE verity_rag_eval WITH LOGIN PASSWORD '...'`. The Actions secret `EVAL_DATABASE_URL` holds the role's session pooler URL (`verity_rag_eval.[project-ref]` as the user name), and `GROQ_API_KEY` the provider key.
- **Data API:** keep it off in the project settings. Verity RAG connects through Postgres only, so the tables are never exposed to the `anon` role.
- **Project paused:** Supabase pauses a free project after a week without activity, and the gate then fails to connect. Restore it from the Supabase dashboard and re-run the job.

## Eval gate budget

The smoke run answers 20 questions, about 90,000 generator tokens when nothing is cached, out of the generator's free 200,000 a day ([design §17](design/06-operations-and-cost.md#17-cost-model)). Local `make eval` runs share that budget. The LLM call cache only carries over between runs of the same PR, so re-runs of an unchanged PR are free.
