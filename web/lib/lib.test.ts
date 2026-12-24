import assert from "node:assert/strict";
import { test } from "node:test";

import { answerParts, pageRange, withoutBold } from "./citations.ts";
import { readEvents } from "./sse.ts";
import type { ApiEvent } from "./types.ts";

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

test("page ranges", () => {
  assert.equal(pageRange(3, 3), "page 3");
  assert.equal(pageRange(3, 4), "pages 3–4");
});
