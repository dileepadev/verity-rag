# What improved my RAG system, and what didn't

Most advice on retrieval-augmented generation (RAG) is a list of things to add: better chunks, hybrid search, a reranker, query rewriting, agents. I wanted to know which of them earn their place on one set of real documents.

So I built [Verity RAG](https://github.com/dileepadev/verity-rag). It answers questions about Sri Lanka's labour law from 64 Acts, ordinances and regulations, 762 pages in all. Answers cite the page they come from, which you can open, and when the documents don't answer a question, it says so. You can [try it here](https://verity-rag-web.vercel.app). It runs on free plans, so the first question after a quiet spell takes a minute or two.

I added one change at a time and measured each one on the same questions.

![Six retrieval changes with their effect on Recall@10 and MRR@10. Headers on each chunk and a large reranker clearly helped. Keyword search and a small reranker lowered the scores.](assets/write-up-steps.svg)

> **In short**
>
> - A one-line header on every chunk helped retrieval most, and it costs nothing at query time.
> - A reranker helped just as clearly, but the good one took nearly two minutes per question on a CPU.
> - Keyword search on its own made results worse. Query rewriting made no difference I could measure.
> - Deciding when *not* to answer is a trade-off you have to pick, not a problem you solve.
> - Letting a model search in steps used five times the tokens and got no more answers right.

## Questions first

Before tuning anything, I had 50 questions with known answers. Each one is tied to exact quotes from the law, so search can be scored without asking an LLM: either the quote was found, or it wasn't.

The set has since grown to 165. In 47 of them the right reply is not a normal answer: the documents don't cover the question, or the question assumes something false. I also set 45 aside as a test split. Those are used once per release and never for tuning. The effects in the chart come from the others.

## The baseline, and how it failed

The first version was the usual starting point: cut the text every 512 tokens, search by embedding similarity, send the best 8 chunks to the LLM. It found 67% of the evidence in its top 10, and 15 of 35 answers weren't fully correct.

The averages don't say why, so I read all 15 failures:

- **In 8 of them, search had found the evidence and ranked it too low.** It was in the top 50, but not among the 8 chunks the model saw.
- **In one, a chunk boundary cut a rule in half.** The top result began in the middle of a sentence, so the model took a condition for the rule itself and stated it with confidence.

So the two things to fix were the chunks and the ranking.

## Three changes that mattered

### 1. Say where each chunk comes from

I split the documents along their own parts and sections instead of every 512 tokens. On average that changed nothing I could measure. What it gave me was a section path for each chunk, which I put in front of the text before embedding it:

```text
Maternity Benefits Ordinance, No. 32 of 1939 > MATERNITY BENEFITS ORDINANCE > Sections 1-2
```

Recall@10, the share of the evidence found in the top 10, went from 0.66 to 0.85. My explanation is that a section of an Act rarely says which Act it belongs to, and now every chunk does. No LLM is involved.

### 2. Rerank

A reranker reads the question together with each of the 50 candidates and orders them again. MRR@10, which rewards putting the first piece of evidence near the top, went from 0.45 to 0.69. When I read the failures again on a later sample of 20 questions, none had evidence sitting just below the cut.

The catch was time: about 110 seconds per question on a laptop CPU. The live app uses a model with 32 million parameters instead of 568 million, on 20 candidates instead of 50. It takes about 4 seconds and gives back part of the quality. The last row of the chart is that trade.

### 3. Decline when the passages are weak

If even the best passage scores poorly, the app declines before it calls the LLM. The question is where to draw the line.

![Unanswerable questions declined against answerable questions declined by mistake, for every threshold. The live app declines 15 of 23 it can't answer and 8 of 82 it can.](assets/write-up-abstention.svg)

A strict threshold declines more of the questions the documents can't answer, and more of those they can. I capped mistakes at 10% and took the best point below that. The questions that slip through are the hard kind: the law covers the topic, but not the detail asked. Two later checks look for those. The model itself can reply that the passages don't contain the answer, and a second model checks each sentence against the passage it cites.

## What didn't help

- **Keyword search.** Merging it with vector search lowered Recall@10 by 0.10. That only just clears the bar for chance, but it's the wrong direction. I kept it because the reranker reorders a wider pool anyway. I never tested the reranker without it, so I can't claim it earns its place.
- **Rewriting the question first.** It added 0.02 to both metrics, which could be chance, and one more LLM call. It's off.
- **More context.** Sending 12 passages instead of 8 used 42% more tokens and got slightly fewer of 20 answers right. That's too few questions to conclude much, but there was no sign of a gain.
- **More thinking.** At high reasoning effort, the small model ran out of output tokens before finishing 5 of 20 answers, even after I raised the limit from 1,024 to 4,096 (17 of 20 before that). On the answers it did finish, it was no better than at medium effort.
- **Trusting an LLM judge.** I checked the judge that grades the answers against 100 labelled ones. Two prompts and a majority vote got its agreement on correctness (Cohen's κ) to 0.67, and my target was 0.70. So I use its scores to compare versions, not as a grade.

## Fixed pipeline or agentic search?

Many products now let the model search for itself, in several steps. So I gave a small model three tools (search, read a section, list a document's sections) and up to 6 calls, and compared it with the fixed pipeline on 20 questions. Half of them are multi-hop: they need passages from more than one place, which is where searching in steps should pay off.

| | Fixed pipeline | Agentic search |
| --- | --- | --- |
| Answers graded correct | 0.62 | 0.49 |
| The same, on the 10 multi-hop questions | 0.62 | 0.47 |
| Share of the evidence sent to the main model | 0.68 | 0.68 |
| Tokens per question | 3,200 | 15,600 |

It found different passages, but not more of the evidence. On the few questions where it did find more, the answer was still wrong. On another question it turned up a regulation with a different deadline, and gave both deadlines.

Twenty questions and two runs are too few to say how much worse agentic search is. But it did no better on any question, for five times the tokens, so the live app keeps the fixed pipeline. A stronger model might search better. The free plan's limits picked this one.

## The price of speed

These are the same 45 test questions, answered by the version with the large reranker and by the live one:

| | Large reranker | Live app |
| --- | --- | --- |
| Evidence found in the top 10 | 0.960 | 0.914 |
| Answers graded correct (uncalibrated judge) | 0.733 | 0.589 |
| Unanswerable questions declined | 0.900 | 0.800 |
| Answerable questions declined by mistake | 0.143 | 0.171 |
| Time for one question | almost 2 minutes | about 5 seconds, asked one at a time |

The drop in correct answers is larger than chance explains. I chose speed anyway, because nobody waits two minutes for an answer, and the README says so next to the numbers.

## What it costs

Nothing, with limits. An answer uses about 3,700 tokens of the main model, and the free plan allows 200,000 a day. That's roughly 50 answers. The app stops at 30 and then shows search results only.

## How far to trust this

- **The samples are small.** The first four rows of the chart rest on 28 questions. That's why it shows intervals, not only averages.
- **I tuned on the questions I measured with.** Only the test split is free of that.
- **No real users yet.** The questions come from official FAQ pages and from the law itself, not from people using the app.
- **I built it with a coding agent.** It also drafted most of the questions and labels, and nobody has labelled them a second time. The [build log](build-log.md) shows some of what it got wrong.

## What I'd do next

First, test the reranker without keyword search, to settle whether hybrid search belongs there. Then get a second person to label the answers, so the judge can be calibrated against something firmer. And collect questions from people who need the answers.

If you're building something similar, write 50 questions before you tune anything, and read every failure. The averages told me that something was wrong. The failures told me what.

The [code](https://github.com/dileepadev/verity-rag), the [questions](https://huggingface.co/datasets/dileepadev/verity-rag-golden-set) and [every report](../evals/reports) are public.
