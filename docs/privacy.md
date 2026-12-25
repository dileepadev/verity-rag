# Privacy

What Verity RAG stores about the people who use it, for how long, and who else receives it. The web app's [privacy page](../web/app/privacy/page.tsx) says the same in fewer words: change both together. The design is in [design §15](design/07-security-and-privacy.md#15-privacy-legal-and-compliance).

The service has no accounts and sets no cookies. People may still describe their own situation in a question, so every question is treated as possibly personal.

## Data inventory

| Data | Personal? | Where | How long |
| --- | --- | --- | --- |
| Question and answer | Possibly | Postgres (`queries`), after emails, phone numbers and NIC numbers are replaced | 30 days |
| Rating, reason and comment | Possibly | Postgres (`feedback`), the comment redacted the same way | 30 days, with its question |
| Traces: timings, token counts, outcome, trace ID | No text; linked to a stored question by its ID for 30 days | Langfuse | Visible for 30 days on the free plan; older ones are hidden but kept |
| Application logs: errors and warnings with trace IDs | No question, answer or IP address | Google Cloud Logging | 30 days |
| IP address | Yes | The API's memory, for rate limits | Until the instance stops |
| IP address in the hosts' own request logs | Yes | Google Cloud, Vercel | The host's retention |
| Daily count of answers | No | Postgres (`daily_usage`) | Kept |
| Light or dark theme, if someone switches it | No | Their own browser (`localStorage`), never sent | Until they clear it |
| Corpus documents | No, public law | Postgres and Supabase Storage | Until removed from `corpus/sources.yaml` |

The LLM call cache is switched off in the API, because it would write questions to disk.

## Who receives a question

| Provider | Receives | Terms |
| --- | --- | --- |
| Groq | The question as typed, and the passages found for it | [Your data](https://console.groq.com/docs/your-data): not retained by default for inference; inputs and outputs may be logged for a limited time for reliability and abuse monitoring, unless Zero Data Retention is on. Stored in the United States |
| Supabase | The redacted question and answer, ratings | [Privacy policy](https://supabase.com/privacy) |
| Google Cloud | The request, in transit | [Privacy notice](https://cloud.google.com/terms/cloud-privacy-notice) |
| Vercel | Page views of the web app; the browser sends questions straight to the API | [Privacy policy](https://vercel.com/legal/privacy-policy) |
| Langfuse | Traces without text | [Privacy policy](https://langfuse.com/privacy). Stored in the United States |

The question goes to Groq before redaction: replacing parts of it could change the answer. Turn on Zero Data Retention in Groq's data controls for the project's organization, so that it isn't logged there either.

## Deletion

- **After 30 days:** a scheduled job in the database deletes old rows from `queries`; their ratings go with them.
- **On request:** people send the answer ID shown under "About this answer". As the database owner: `DELETE FROM queries WHERE trace_id = '[answer ID]';`

## Using ratings to improve the system

An answer rated as unhelpful may be reviewed. If its question becomes a test question, it is rewritten so that it describes no real person before it goes into the public golden set.

## Laws

The design follows the principles that the GDPR and Sri Lanka's Personal Data Protection Act, No. 9 of 2022, share: collect little, say why, and delete on time. This page isn't legal advice or a compliance statement.
