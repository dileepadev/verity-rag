import { Fragment } from "react";

import { Feedback } from "@/components/feedback";
import { Passages } from "@/components/passages";
import { answerParts, pageRange, withoutBold } from "@/lib/citations";
import type { Done, SearchOnlyReason, Source, Verified } from "@/lib/types";

const SEARCH_ONLY: Record<SearchOnlyReason, string> = {
  generation_off: "Written answers are switched off at the moment.",
  daily_limit: "Today's written answers are used up. They start again at midnight UTC.",
  llm_unavailable: "Written answers are unavailable at the moment.",
};

const CHECKS: Record<Verified, string> = {
  supported: "The cited passage supports this",
  partial: "The cited passage supports part of this",
  unsupported: "The cited passage doesn't support this",
  unchecked: "Not checked",
};

export function Answer({
  text,
  sources,
  result,
  onOpen,
}: {
  text: string;
  sources: Source[];
  result: Done | null;
  onOpen: (source: Source) => void;
}) {
  if (result?.mode === "search_only") {
    return (
      <p>
        {result.reason && SEARCH_ONLY[result.reason]} These are the closest passages to your
        question.
      </p>
    );
  }
  if (result?.abstained) {
    return (
      <div className="flex flex-col gap-4">
        <p className="font-serif text-lg">
          The documents here don&apos;t clearly answer this, so there is no answer. The closest
          sections are below.
        </p>
        <Passages sources={result.closest} onOpen={onOpen} />
        <Feedback traceId={result.trace_id} abstained />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-5">
      <AnswerText text={result?.answer ?? text} sources={sources} onOpen={onOpen} />
      {result && <About result={result} onOpen={onOpen} />}
      {result && <Feedback traceId={result.trace_id} />}
    </div>
  );
}

function AnswerText({
  text,
  sources,
  onOpen,
}: {
  text: string;
  sources: Source[];
  onOpen: (source: Source) => void;
}) {
  return (
    <p data-testid="answer" className="font-serif text-lg leading-relaxed whitespace-pre-line">
      {answerParts(text).map((part, index) => {
        if (part.kind === "text") return <Fragment key={index}>{part.text}</Fragment>;
        if (part.kind === "strong") return <strong key={index}>{part.text}</strong>;
        const source = sources.find(({ id }) => id === part.label);
        if (!source) return null;
        return (
          <button
            key={index}
            type="button"
            onClick={() => onOpen(source)}
            aria-label={`Source ${part.label}: ${source.document}, ${pageRange(source.page_start, source.page_end)}`}
            className="mx-0.5 inline-flex min-h-6 min-w-6 items-center justify-center rounded bg-marker px-1.5 align-baseline font-sans text-sm font-medium text-marker-foreground outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {part.label}
          </button>
        );
      })}
    </p>
  );
}

function About({ result, onOpen }: { result: Done; onOpen: (source: Source) => void }) {
  const cited = new Set(result.sentences.flatMap((sentence) => sentence.citations));
  const sources = result.sources.filter((source) => cited.has(source.id));
  return (
    <details className="rounded-lg border bg-card p-4">
      <summary className="cursor-pointer font-medium">About this answer</summary>
      <div className="mt-4 flex flex-col gap-5 text-sm">
        <div>
          <h3 className="mb-2 font-medium">Sources</h3>
          <ul className="flex flex-col gap-2">
            {sources.map((source) => (
              <li key={source.id}>
                <button
                  type="button"
                  onClick={() => onOpen(source)}
                  className="text-left underline underline-offset-4"
                >
                  {source.id}: {source.document}, {pageRange(source.page_start, source.page_end)}
                </button>
                <span className="block text-muted-foreground">
                  {source.effective_date
                    ? `In effect from ${source.effective_date}`
                    : "Effective date not stated in the document"}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 font-medium">Automatic check of each cited sentence</h3>
          <ul className="flex flex-col gap-3">
            {result.sentences.map((sentence, index) => (
              <li key={index}>
                {withoutBold(sentence.text)}
                <span
                  className={`block ${sentence.verified === "supported" ? "text-muted-foreground" : "text-destructive"}`}
                >
                  {CHECKS[sentence.verified]} ({sentence.citations.join(", ")})
                </span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-muted-foreground">
          Answer ID: <code className="break-all">{result.trace_id}</code>
        </p>
      </div>
    </details>
  );
}
