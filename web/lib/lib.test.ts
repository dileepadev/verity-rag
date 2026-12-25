import assert from "node:assert/strict";
import { test } from "node:test";

import { answerParts, pageRange, withoutBold } from "./citations.ts";
import { asText, checkSummary, citedSources, modelName, seconds, snippet } from "./format.ts";
import { readEvents } from "./sse.ts";
import type { ApiEvent, Sentence, Source } from "./types.ts";

async function collect(chunks: string[]): Promise<ApiEvent[]> {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  const events: ApiEvent[] = [];
  for await (const event of readEvents(body)) events.push(event);
  return events;
}

test("events are read whole however the stream is cut", async () => {
  const stream = 'event: token\ndata: {"text":"Ten"}\n\nevent: token\ndata: {"text":" days"}\n\n';
  const expected = [
    { name: "token", data: { text: "Ten" } },
    { name: "token", data: { text: " days" } },
  ];
  assert.deepEqual(await collect([stream]), expected);
  assert.deepEqual(await collect([...stream]), expected);
});

test("an unfinished event is dropped", async () => {
  assert.deepEqual(await collect(['event: token\ndata: {"te']), []);
});

test("an answer is split at its citations", () => {
  assert.deepEqual(answerParts("Ten days [S1, S3]. **Note** [S2]"), [
    { kind: "text", text: "Ten days " },
    { kind: "cite", label: "S1" },
    { kind: "cite", label: "S3" },
    { kind: "text", text: ". " },
    { kind: "strong", text: "Note" },
    { kind: "text", text: " " },
    { kind: "cite", label: "S2" },
  ]);
});

test("the other ways models write citations", () => {
  const labels = (answer: string) =>
    answerParts(answer).flatMap((part) => (part.kind === "cite" ? [part.label] : []));
  assert.deepEqual(labels("Ten days【S4】."), ["S4"]);
  assert.deepEqual(labels("Ten days [S1 § 56(2)] and 【S2†L3-L5】"), ["S1", "S2"]);
  assert.deepEqual(labels("See [Form BS1] and [1]"), []);
});

test("a citation that is still streaming stays text", () => {
  assert.deepEqual(answerParts("Ten days [S"), [{ kind: "text", text: "Ten days [S" }]);
});

test("a checked sentence shows no bold markers", () => {
  assert.equal(withoutBold("**Twelve weeks** of leave"), "Twelve weeks of leave");
  assert.equal(withoutBold("half a **pair"), "half a pair");
});

test("narrow and no-break spaces become normal ones", () => {
  assert.deepEqual(answerParts("is\u202f30,000\u00a0rupees"), [
    { kind: "text", text: "is 30,000 rupees" },
  ]);
  assert.equal(withoutBold("**1\u202fJanuary** 2026"), "1 January 2026");
});

test("page ranges", () => {
  assert.equal(pageRange(3, 3), "page 3");
  assert.equal(pageRange(3, 4), "pages 3–4");
});

const source = (id: string, url: string | null = null) =>
  ({ id, document: "Leave Act", page_start: 2, page_end: 3, url }) as Source;
const sentence = (verified: Sentence["verified"], ...citations: string[]): Sentence => ({
  text: "Ten days.",
  citations,
  verified,
});

test("how an answer was made", () => {
  assert.equal(modelName("openai/gpt-oss-120b"), "gpt-oss-120b");
  assert.equal(modelName("gpt-oss-120b"), "gpt-oss-120b");
  assert.equal(seconds(5678), "5.7 s");
  const sentences = [sentence("supported", "S1"), sentence("partial", "S1", "S3")];
  assert.equal(checkSummary(sentences), "1 of 2 cited sentences supported");
  assert.equal(checkSummary(sentences.slice(0, 1)), "1 of 1 cited sentence supported");
  const cited = citedSources(sentences, [source("S1"), source("S2"), source("S3")]);
  assert.deepEqual(
    cited.map(({ id }) => id),
    ["S1", "S3"],
  );
});

test("a copied answer keeps its sources", () => {
  assert.equal(
    asText("**Ten** days【S1】.", [source("S1", "https://example.org/act.pdf")]),
    "Ten days[S1].\n\n[S1] Leave Act, pages 2–3 https://example.org/act.pdf",
  );
});

test("a passage from a table reads as text", () => {
  assert.equal(snippet("| Grade | Pay |\n|-------|:---:|\n| One | Rs 500 |"), "Grade Pay One Rs 500");
  assert.equal(snippet("Ten days - or more"), "Ten days - or more");
});
