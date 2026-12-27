# Runbook

Operations for Verity RAG ([design §13](design/06-operations-and-cost.md#13-observability-and-operations)). Incidents and rollbacks: [When something breaks](#when-something-breaks).

## Hosted eval index (Supabase)

The CI eval gate ([design §12.5](design/05-evaluation.md#125-ci-gating)) reads the index on the Supabase project `verity-rag` with the read-only role `verity_rag_eval`. The API reads the same database as `verity_rag_app`. Ingestion runs from your machine as the database owner, or as `verity_rag_ingest` when no migration is needed.

- **Owner connection:** put the session pooler URL (IPv4) with the database password in `.env` as `HOSTED_DATABASE_URL`. CI never sees it.
- **Migrate and load the index:** `DATABASE_URL="$HOSTED_DATABASE_URL" make migrate ingest`. Ingestion re-embeds only the documents whose file, chunker or embedding model changed.
- **After merging an ingestion or chunking change:** run the same command from `main`, so the hosted index matches the default config again. Until then, the gate measures PRs against the old index.
- **Eval role password:** set once, as the owner: `ALTER ROLE verity_rag_eval WITH LOGIN PASSWORD '...'`. The Actions secret `EVAL_DATABASE_URL` holds the role's session pooler URL (`verity_rag_eval.[project-ref]` as the user name), and `GROQ_API_KEY` the provider key.
- **Data API:** keep it off in the project settings (Integrations, Data API). Verity RAG connects through Postgres only. Supabase grants its API roles `anon` and `authenticated` every privilege on new tables, so migration `0003` revokes them on the index tables as well, and `0007` on every table, for `service_role` too.
- **Project paused:** Supabase pauses a free project after a week without activity, and the gate then fails to connect. Restore it from the Supabase dashboard and re-run the job.

## Eval gate budget

The smoke run answers 20 questions, about 90,000 generator tokens when nothing is cached, out of the generator's free 200,000 a day ([design §17](design/06-operations-and-cost.md#17-cost-model)). The generator also has a free limit of 100 requests a day. A gate run sends 20 for the smoke questions and 20 for the prompt-injection set, so two full gate runs a day is about the most that fits. Both limits count over a rolling 24 hours: used-up requests come back one at a time, about every 14 minutes. Local `make eval` runs share that budget. The LLM call cache only carries over between runs of the same PR, so re-runs of an unchanged PR are free.

## Add a source, or replace a link that stopped working

1. Add the document to `corpus/sources.yaml`, with a link on a host in `ingest.allowed_hosts` ([configs/default.yaml](../configs/default.yaml)).
2. If the site can replace a file under the same name, pin the PDF's hash: add the output of `sha256sum` as `sha256`. The fetcher then refuses any other file. The Acts from the Ministry of Labour's site are pinned.
3. Run `make ingest`. For a pinned source with another hash, the ingestion report shows both hashes: compare the new file with the official PDF before you change the pin.

If a pinned document can't be downloaded any more, save a copy as `data/raw/[id].pdf`, where `[id]` is the source's ID. The fetcher checks its hash and uses it instead of the link.

## Traces and the dashboard (Langfuse)

The API sends one OpenTelemetry trace per request ([design §8.11](design/03-components.md#811-observability-summary-details-in-13)) when these two variables are set, and none otherwise. The project is in Langfuse's US region, and a key works only in its own region. The project's own keys are under **Settings → API keys** in Langfuse:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=https://us.cloud.langfuse.com/api/public/otel
OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer [secret key],langfuse-project-id=[project ID],x-langfuse-ingestion-version=4"
```

A request's root span is `verity_rag.request`. Its metadata has the fields below, and the `chat [role]` spans (`generator` answers, `small` verifies) carry the model and its tokens. The live service's traces have the environment `production`. No span holds a question, an answer, a prompt or an error message; look the trace ID up in the `queries` table for the redacted question and answer.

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

## Deploy the API (Cloud Run)

Merging to `main` builds the image and deploys it once CI passes ([deploy.yml](../.github/workflows/deploy.yml)). Until the setup below is done, the workflow skips itself.

**Once, in this order:**

1. **Hosted database:** as the owner, bring the tables up to date and load the index of the served pipeline (`api.pipeline` in `configs/default.yaml`). The two index versions sit side by side, so the eval gate keeps its own:

   ```bash
   DATABASE_URL="$HOSTED_DATABASE_URL" make migrate
   DATABASE_URL="$HOSTED_DATABASE_URL" make ingest E=serving
   ```

2. **The API's database role:** in the Supabase SQL editor, `ALTER ROLE verity_rag_app WITH LOGIN PASSWORD '...'`. Its connection string is the session pooler URL with the user name `verity_rag_app.[project ref]`. It can write questions but not read them back.
3. **Retention:** check that the nightly job exists: `SELECT jobname, schedule, active FROM cron.job;` should list `delete-old-queries`. To see its last runs: `SELECT * FROM cron.job_run_details ORDER BY runid DESC LIMIT 5;`.
4. **Page images:** put `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in `.env`, then run `make upload-pages`.
5. **Google Cloud:** create a project with billing on, sign in with `gcloud auth login`, then run the setup script. It asks for the four secrets without showing them, and it can be run again safely:

   ```bash
   GCP_PROJECT_ID=[project ID] BILLING_ACCOUNT=[account ID] infra/setup.sh
   ```

6. **GitHub:** set the Actions variables the script prints, then start the first deploy: `gh workflow run deploy.yml`. Its last step fails this first time, because the API isn't public yet.
7. **Make it public**, once: `gcloud run services add-iam-policy-binding verity-rag-api --region [region] --member allUsers --role roles/run.invoker`.
8. **Groq:** turn on Zero Data Retention in the console's data controls.

**Limits worth knowing:**

- The instance's disk is in memory, so the downloaded models (2.4 GB) count towards its 4 GiB. Measured in a local container with the same limits: 3.4 GB used, ready 38 s after the models are downloaded, 1.7 to 2.9 s a search.
- The free tier covers 180,000 vCPU-seconds and 360,000 GiB-seconds a month: about 25 hours of request time.
- The registry's free 0.5 GB holds one image (0.35 GB). The cleanup policy removes the previous one within a day.
- Google's front end may answer paths that end in `z` itself, so check the live service with `/v1/search`, not `/healthz`. The startup probe is internal and isn't affected.

## Deploy the web app (Vercel)

Import the repository in Vercel with `web` as the root directory. Set `NEXT_PUBLIC_API_URL` to the Cloud Run address, and set the `WEB_ORIGIN` Actions variable to the web app's address, so the API's CORS rules let it in. Vercel then deploys `main` and gives every PR a preview. Previews can't call the live API: their address isn't an allowed origin.

## When something breaks

| Symptom | Do this |
| --- | --- |
| Groq is down or its limits are used up | Nothing at first: search-only mode starts by itself at the daily limit. To force it: `gcloud run services update verity-rag-api --region [region] --update-env-vars GENERATION_ENABLED=false`. The next deploy turns it back on |
| Answers got worse after a deploy | Deploy the last good commit: `gh workflow run deploy.yml -f ref=[commit]`. Older images are deleted, so this rebuilds it. Then add the failing questions to the golden set |
| Someone uses up the daily answers | Lower `DAILY_REQUEST_LIMIT` in `infra/service.yaml` or the rate limits in `configs/default.yaml` |
| "The document index is unavailable" | Supabase pauses a free project after a week without activity. Restore it from the dashboard |
| A document was parsed badly | Take it out of `corpus/sources.yaml` or fix the parser settings, run `make ingest`, and compare the ingestion reports |
| The first answer after a break is slow | Expected: the instance starts and downloads its models |
| Google Cloud sends a budget alert, or someone floods the API | Close the API to everyone: `gcloud run services remove-iam-policy-binding verity-rag-api --region [region] --member allUsers --role roles/run.invoker`. The web app then can't reach it. Open it again with `add-iam-policy-binding` and the same options |
| A secret leaked | Revoke it at the provider first, then add the new value: `gcloud secrets versions add [name] --data-file=-`, and deploy |
