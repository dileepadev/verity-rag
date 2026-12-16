---
status: accepted
date: 2026-12-16
---

# Judge and small-task models after Groq retired Llama 3.x

## Context and problem statement

Design [§17.1](../design/06-operations-and-cost.md#171-models) gave the judge `llama-3.3-70b-versatile` and small tasks (query rewrite, verifier) `llama-3.1-8b-instant`. Groq shut down its Llama 3.x text models on 2026-08-16 ([deprecations](https://console.groq.com/docs/deprecations)), so neither model can be called. The judge must be a strong model from a different family than the generator `openai/gpt-oss-120b` ([§12.3](../design/05-evaluation.md#123-llm-as-judge-and-proving-its-trustworthy)), and every model must be on Groq's free plan ([§17](../design/06-operations-and-cost.md#17-cost-model)). Which live models take these two roles?

## Considered options

Measured on 2026-12-16 from Groq's live `/models` list and one call per model with the project's free-plan key (limits from the response headers):

| Model | Family | Groq status | Context | Free limits |
| --- | --- | --- | --- | --- |
| `qwen/qwen3.8-27b` | Alibaba Qwen | Preview | 131,072 | 100 requests/day, 8,000 tokens/min |
| `allam-2-7b` | SDAIA | Listed by `/models`, not on the models page | 4,096 | 100 requests/day, 6,000 tokens/min |
| `openai/gpt-oss-120b` | OpenAI gpt-oss | Production | 131,072 | 100 requests/day, 8,000 tokens/min |
| `openai/gpt-oss-20b` | OpenAI gpt-oss | Production | 131,072 | 100 requests/day, 8,000 tokens/min |

- Judge: `qwen/qwen3.8-27b`, `allam-2-7b`, or `openai/gpt-oss-120b` (same family as the generator).
- Small tasks: `openai/gpt-oss-20b` (Groq's named replacement for `llama-3.1-8b-instant`), or `qwen/qwen3.8-27b`.

## Decision outcome

Chosen options, by the maintainer:

- **Judge:** `qwen/qwen3.8-27b` with `reasoning_effort: low`, because it is the only live, free model from a different family with room for the judge's inputs. `allam-2-7b`'s 4,096-token context cannot hold the 8 cited passages of up to 512 tokens each plus the question, the gold answer and the system answer.
- **Small tasks:** `openai/gpt-oss-20b`, Groq's own replacement, in production status. Keeping Qwen for the judge alone also keeps the judge's daily limit for evals.
- **Fallback judge:** `openai/gpt-oss-120b`, if Groq retires `qwen/qwen3.8-27b`. It is the generator's own model, so a same-family bias is possible; the switch needs a new ADR, and the judge must pass calibration again (κ ≥ 0.70) before its results are used.

**Update, 2026-12-16 (#13):** the judge runs with `reasoning_effort: none`. On the free plan `qwen/qwen3.8-27b` allows 1,000 output tokens a minute, and with `low` one judge call used 700 to 1,000 of them, nearly all reasoning; the first E0 run stopped when Groq refused a single call as larger than the limit. Without reasoning a judge reply is about 40 to 50 tokens of JSON. Calibration (#20) measures whether the judge is good enough without reasoning.

A live judge-shaped call on 2026-12-16 (question, gold answer, system answer and 8 real EPF Act chunks: 3,970 input tokens) returned valid JSON in 1.8 seconds, with 603 output tokens, 489 of them reasoning. It marked an answer whose citation did not support it as unfaithful, which was correct.

### Consequences

- Good, because every role points to a live model, and the judge comes from a different family than the generator, as §12.3 requires.
- Good, because each model has its own free daily limit, so evals don't use up the generator's or the small tasks' requests.
- Bad, because `qwen/qwen3.8-27b` is a preview model, which Groq says "may be discontinued at short notice". Then the fallback applies, with re-calibration.
- Bad, because the judge allows 100 requests a day and 8,000 tokens a minute. One E0 run (50 golden questions) fits in a day at about 1–2 calls a minute; a 100-answer calibration pass needs two days of the judge's limit.
- Neutral: ablation E6 now compares `gpt-oss-120b` with `gpt-oss-20b` and their reasoning effort. Qwen is left out of E6, so the judge never grades its own answers.

## More information

- Issue: [#67](https://github.com/dileepadev/verity-rag/issues/67). The small-task switch was first made in [#9](https://github.com/dileepadev/verity-rag/issues/9) (PR [#68](https://github.com/dileepadev/verity-rag/pull/68)) without an ADR; this record covers it.
- Config: [`configs/default.yaml`](../../configs/default.yaml), `llm.roles`.
- Design: [§12.3](../design/05-evaluation.md#123-llm-as-judge-and-proving-its-trustworthy), [§12.4](../design/05-evaluation.md#124-ablation-plan), [§17.1](../design/06-operations-and-cost.md#171-models), [ADR-006](../design/10-decisions-and-deliverables.md#25-architecture-decision-records).
- Groq pages read on 2026-12-16: [models](https://console.groq.com/docs/models), [reasoning](https://console.groq.com/docs/reasoning), [deprecations](https://console.groq.com/docs/deprecations).
