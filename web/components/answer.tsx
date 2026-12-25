import { RotateCcw } from "lucide-react";
import { Fragment, type ReactNode } from "react";

import { CopyButton } from "@/components/copy-button";
import { Feedback } from "@/components/feedback";
import { About, MadeBy } from "@/components/made-by";
import { Passages } from "@/components/passages";
import { Button } from "@/components/ui/button";
import { answerParts, pageRange } from "@/lib/citations";
import { asText, citedSources } from "@/lib/format";
import type { Done, SearchOnlyReason, Source } from "@/lib/types";

const SEARCH_ONLY: Record<SearchOnlyReason, string> = {
  generation_off: "Written answers are switched off at the moment.",
  daily_limit: "Today's written answers are used up. They start again at midnight UTC.",
  llm_unavailable: "Written answers are unavailable at the moment.",
};

const DECLINED: Record<NonNullable<Done["gate"]>, string> = {
  retrieval: "No passage was close enough to the question, so nothing was written.",
  model: "The writing model read the passages and didn't find the answer in them.",
  verifier: "An answer was written, but the check found too little support for it.",
};

const CARD = "rounded-[2rem] border bg-card p-6 sm:p-9";

type Props = {
  text: string;
  sources: Source[];
  result: Done | null;
  onOpen: (source: Source) => void;
  onReset: () => void;
};

export function Answer({ text, sources, result, onOpen, onReset }: Props) {
  if (!result) {
    return (
      <div className={`${CARD} max-w-3xl`}>
        <AnswerText text={text} sources={sources} onOpen={onOpen} />
      </div>
    );
  }
  if (result.mode === "search_only" || result.abstained) {
    return <NoAnswer result={result} onOpen={onOpen} onReset={onReset} />;
  }
  const answer = result.answer ?? text;
  const cited = citedSources(result.sentences, result.sources);
  return (
    <div className="grid items-start gap-x-8 gap-y-8 lg:grid-cols-[minmax(0,1fr)_23rem]">
      <div className={`${CARD} flex min-w-0 flex-col gap-7`}>
        <AnswerText text={answer} sources={sources} onOpen={onOpen} />
        <MadeBy result={result} />
        <Actions onReset={onReset}>
          <CopyButton text={asText(answer, cited)} label="Copy answer" />
        </Actions>
      </div>
      <section aria-label="Sources" className="flex flex-col gap-3 lg:row-span-2">
        <h3 className="font-heading text-xl font-semibold tracking-tight">Cited passages</h3>
        <Passages sources={cited} onOpen={onOpen} labelled />
      </section>
      <div className="flex min-w-0 flex-col gap-6">
        <Feedback traceId={result.trace_id} />
        <About result={result} />
      </div>
    </div>
  );
}

function NoAnswer({ result, onOpen, onReset }: Omit<Props, "text" | "sources" | "result"> & { result: Done }) {
  const declined = result.abstained;
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      {declined ? (
        <div className="flex flex-col gap-2">
          <p className="font-heading text-2xl leading-snug font-medium tracking-tight text-balance">
            The documents here don&apos;t clearly answer this, so there is no answer. The closest
            sections are below.
          </p>
          {result.gate && <p className="text-muted-foreground">{DECLINED[result.gate]}</p>}
        </div>
      ) : (
        <p className="font-heading text-2xl leading-snug font-medium tracking-tight text-balance">
          {result.reason && SEARCH_ONLY[result.reason]} These are the closest passages to your
          question.
        </p>
      )}
      <Passages sources={declined ? result.closest : result.sources} onOpen={onOpen} />
      <MadeBy result={result} />
      <Actions onReset={onReset} />
      {declined && <Feedback traceId={result.trace_id} abstained />}
      <About result={result} />
    </div>
  );
}

function Actions({ onReset, children }: { onReset: () => void; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap gap-2">
      {children}
      <Button type="button" variant="outline" onClick={onReset}>
        <RotateCcw />
        Ask another question
      </Button>
    </div>
  );
}

function AnswerText({ text, sources, onOpen }: Pick<Props, "text" | "sources" | "onOpen">) {
  return (
    <p
      data-testid="answer"
      className="max-w-[60ch] text-xl leading-relaxed whitespace-pre-line sm:text-2xl sm:leading-relaxed"
    >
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
            className="mx-1 inline-flex min-h-6 min-w-6 items-center justify-center rounded bg-marker px-1.5 align-middle text-sm font-medium text-marker-foreground outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring"
          >
            {part.label}
          </button>
        );
      })}
    </p>
  );
}
