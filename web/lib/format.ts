import { answerParts, pageRange } from "./citations.ts";
import type { Sentence, Source } from "./types.ts";

/** A model's name without its publisher: `openai/gpt-oss-120b` gives `gpt-oss-120b`. */
export function modelName(id: string): string {
  return id.slice(id.lastIndexOf("/") + 1);
}

export function seconds(milliseconds: number): string {
  return `${(milliseconds / 1000).toFixed(1)} s`;
}

export function checkSummary(sentences: Sentence[]): string {
  const supported = sentences.filter(({ verified }) => verified === "supported").length;
  const noun = sentences.length === 1 ? "cited sentence" : "cited sentences";
  return `${supported} of ${sentences.length} ${noun} supported`;
}

export function citedSources(sentences: Sentence[], sources: Source[]): Source[] {
  const cited = new Set(sentences.flatMap(({ citations }) => citations));
  return sources.filter(({ id }) => cited.has(id));
}

/** An answer and its sources as plain text, for the clipboard. */
export function asText(answer: string, cited: Source[]): string {
  const text = answerParts(answer)
    .map((part) => (part.kind === "cite" ? `[${part.label}]` : part.text))
    .join("");
  const list = cited.map(
    ({ id, document, page_start, page_end, url }) =>
      `[${id}] ${document}, ${pageRange(page_start, page_end)}${url ? ` ${url}` : ""}`,
  );
  return [text, "", ...list].join("\n");
}

/** A passage as running text, without the pipes and rules of a Markdown table. */
export function snippet(text: string): string {
  return text
    .replace(/\|(\s*:?-{3,}:?\s*\|)+/g, " ")
    .replace(/\s*\|[\s|]*/g, " ")
    .trim();
}
