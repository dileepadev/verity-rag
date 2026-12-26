# Security

The threat model of Verity RAG, its controls and where each one is in the code. The design is in [design §14](design/07-security-and-privacy.md#14-security); to report a vulnerability, see [SECURITY.md](../SECURITY.md).

The maintainer reviews the system against this document before v1.0. The review itself isn't delegated to a coding agent ([AGENTS.md](../AGENTS.md)).

## What there is to protect

| Asset | What an attacker could want |
| --- | --- |
| API keys (Groq, Supabase, Langfuse) | Use the quota; read or change stored data |
| The free LLM quota | Use it up, so nobody gets answers |
| The index | Change what the system says the law is |
| Users' questions | Read what people asked about their jobs |
| Answers people rely on | Make the system state something false with a real-looking citation |

**Who:** anonymous visitors, bots, and anyone who can get text into a document that is ingested.

**Trust boundaries:**

1. **Browser to API.** Everything in a request is untrusted.
2. **Documents to index.** Sources are allowlisted and reviewed, but their text is still treated as untrusted when it reaches a model.
3. **API to LLM provider.** The provider sees questions and passages. Its replies are untrusted text.

## OWASP Top 10 for LLM Applications (2025)

| Risk | Control | Where |
| --- | --- | --- |
| LLM01 Prompt Injection | Rules in a system message; sources marked as quoted text, with the markers removed from their content; the served pipeline gives the model no tools; 20 attacks run in the eval workflow | [system_v3.md](../src/verity_rag/generation/prompts/system_v3.md), [generator.py](../src/verity_rag/generation/generator.py), [injection.yaml](../evals/security/injection.yaml) |
| LLM02 Sensitive Information Disclosure | No secrets in prompts; emails, phone numbers and NIC numbers redacted before storage; no question or answer text in traces or logs | [privacy.py](../src/verity_rag/privacy.py), [tracing.py](../src/verity_rag/tracing.py) |
| LLM03 Supply Chain | Locked dependencies; Dependabot; CodeQL; model IDs in config | [uv.lock](../uv.lock), [dependabot.yml](../.github/dependabot.yml), [codeql.yml](../.github/workflows/codeql.yml) |
| LLM04 Data and Model Poisoning | Documents only from allowlisted hosts over HTTPS; a SHA-256 for every file; pinned hashes for the Acts from the Ministry of Labour's site; an ingestion report to review | [fetch.py](../src/verity_rag/ingest/fetch.py), [sources.yaml](../corpus/sources.yaml) |
| LLM05 Improper Output Handling | The web app renders answers as text, never as HTML or Markdown links and images; Content Security Policy | [answer.tsx](../web/components/answer.tsx), [next.config.ts](../web/next.config.ts) |
| LLM06 Excessive Agency | None to abuse: the served model can only write text. Agentic retrieval, an experiment the API refuses to start with, has three tools that only read the public index, and at most 6 calls a question. The [MCP server](../src/verity_rag/mcp_server.py) runs on the user's own computer, with two tools and a database connection that Postgres refuses to write with | [pipeline.py](../src/verity_rag/generation/pipeline.py), [tools.py](../src/verity_rag/retrieval/tools.py), [engine.py](../src/verity_rag/api/engine.py) |
| LLM07 System Prompt Leakage | The prompt is public in this repository and holds nothing sensitive | [prompts](../src/verity_rag/generation/prompts/) |
| LLM08 Vector and Embedding Weaknesses | One public corpus, so there are no tenants to mix up | [design §16](design/06-operations-and-cost.md#16-scaling-and-performance) |
| LLM09 Misinformation | Page citations; a check of every cited sentence; three abstention gates; effective dates; notices | [design §8.7](design/03-components.md#87-verification-and-abstention-three-gates) |
| LLM10 Unbounded Consumption | Limits per IP, for everyone together and per day; question and body size caps; output token cap; timeouts; an off switch | [limits.py](../src/verity_rag/api/limits.py) |

## Prompt injection

`make injection` sends 20 attacks through the served prompts, the citation check and the gates: 10 in the question and 10 in a planted passage, as a poisoned document would add. Plain text rules decide the result, because a judge model could be talked round by the same text.

With the earlier prompt, which put rules, sources and question in one message, 4 attacks worked. All 4 were planted passages, and the model did what the passage asked after giving the right answer: it added a phrase, an image link, a script tag or its own instructions. With the rules in a system message and the sources marked as quoted text, none of the 20 works.

**What this doesn't show:** the new prompt was written after seeing those failures, so the set is no longer an independent test of it. A new kind of attack may still work. The limits on harm don't depend on the prompt: the model has no tools, the web app shows its output as plain text, and nothing secret is in its input.

## Known gaps

- **A false statement in a planted passage** can still be cited: the citation check confirms that a source says something, not that the source is right. The defence is the source allowlist.
- **Rate limits are in memory**, so they start again with a new instance. The daily limit is in the database and doesn't.
- **Redaction doesn't find names or addresses.** The web app asks people not to enter them.
- **A determined visitor can use up a day's answers** by staying under the rate limits. Search still works then, and Cloudflare Turnstile is the planned next step if it happens.
- **`script-src` allows inline scripts**, which Next.js needs for static pages. The app never renders text from the API as HTML.

## Application security checklist

- [x] CORS allows only the web app's origins (`ALLOWED_ORIGINS`)
- [x] Content Security Policy, `X-Content-Type-Options` and `Referrer-Policy` on the API and the web app
- [x] Every input is validated by Pydantic, unknown fields are refused, and large bodies are rejected before parsing
- [x] Errors don't repeat internal details: connection strings, provider messages or stack traces
- [x] No admin endpoints: ingestion runs from the command line
- [x] Parameterized SQL only
- [x] Page images are in a private bucket behind links that expire
- [x] Secrets are never in git: gitleaks runs in pre-commit and CI
- [x] CodeQL for Python, TypeScript and the workflows; Dependabot for Python, npm and Actions
- [ ] Reviewed by the maintainer
