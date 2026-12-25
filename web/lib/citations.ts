export type Part =
  | { kind: "text"; text: string }
  | { kind: "strong"; text: string }
  | { kind: "cite"; label: string };

// Models also write 【S1】, or a section or line range next to the label: [S1 § 4], 【S1†L3】
// (src/verity_rag/generation/citations.py has the full list).
const MARKS =
  /[[【]([^[\]【】\n]{0,200}?(?<![A-Za-z0-9])S\d+[^[\]【】\n]{0,200})[\]】]|\*\*([^*\n]+)\*\*/g;
const LABEL = /(?<![A-Za-z0-9])S\d+/g;
// Models put narrow and no-break spaces around numbers, which look squashed and wrap badly.
const SPACES = /[\u00a0\u2009\u202f]/g;

/** An answer as text, bold text and one part per cited source: `[S1, S3]` gives two. */
export function answerParts(raw: string): Part[] {
  const answer = raw.replace(SPACES, " ");
  const parts: Part[] = [];
  let end = 0;
  for (const match of answer.matchAll(MARKS)) {
    if (match.index > end) parts.push({ kind: "text", text: answer.slice(end, match.index) });
    if (match[1]) {
      for (const label of new Set(match[1].match(LABEL))) parts.push({ kind: "cite", label });
    } else {
      parts.push({ kind: "strong", text: match[2] });
    }
    end = match.index + match[0].length;
  }
  if (end < answer.length) parts.push({ kind: "text", text: answer.slice(end) });
  return parts;
}

/** A sentence without bold markers: a pair can start in one sentence and end in the next. */
export function withoutBold(sentence: string): string {
  return sentence.replaceAll("**", "").replace(SPACES, " ");
}

export function pageRange(start: number, end: number): string {
  return start === end ? `page ${start}` : `pages ${start}–${end}`;
}
