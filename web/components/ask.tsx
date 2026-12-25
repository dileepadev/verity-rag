"use client";

import { ArrowUp } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Answer } from "@/components/answer";
import { CitationViewer } from "@/components/citation-viewer";
import { Progress } from "@/components/progress";
import { Stage } from "@/components/stage";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, ask, wake } from "@/lib/api";
import { DEMO, DOCUMENTS } from "@/lib/site";
import type { Done, Meta, Source } from "@/lib/types";

const MAX_CHARS = 1000; // the API's limit
const EXAMPLES = [
  "What is the national minimum wage in 2026?",
  "How is overtime paid to shop and office employees?",
  "When does an employer have to pay gratuity?",
  "How much notice must my landlord give me?", // not covered, so it is declined
];

type Phase = "idle" | "searching" | "writing" | "done";

/** The question box and its answer. `figure` and `children` show until a question is asked. */
export function Ask({ figure, children }: { figure: ReactNode; children: ReactNode }) {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [text, setText] = useState("");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [result, setResult] = useState<Done | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<Source | null>(null);
  const running = useRef<AbortController | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const answer = useRef<HTMLElement>(null);
  const woken = useRef(false);

  useEffect(() => () => running.current?.abort(), []);

  const idle = phase === "idle";
  const busy = phase === "searching" || phase === "writing";

  // On a phone the answer starts below the question box.
  useEffect(() => {
    if (phase === "searching") answer.current?.scrollIntoView({ block: "nearest" });
  }, [phase]);

  function reset() {
    setQuestion("");
    setPhase("idle");
    box.current?.focus();
    window.scrollTo({ top: 0 });
  }

  async function submit(value: string) {
    const trimmed = value.trim();
    if (!trimmed || busy) return;
    const controller = new AbortController();
    running.current = controller;
    setAsked(trimmed);
    setText("");
    setMeta(null);
    setResult(null);
    setError("");
    setPhase("searching");
    let finished = false;
    try {
      for await (const event of ask(trimmed, controller.signal)) {
        if (event.name === "meta") {
          setMeta(event.data);
          setText("");
          setPhase("writing");
        } else if (event.name === "token") {
          setText((current) => current + event.data.text);
        } else if (event.name === "done") {
          finished = true;
          setResult(event.data);
        } else if (event.name === "error") {
          finished = true;
          setText("");
          setError(event.data.message);
        }
      }
      if (!finished) throw new ApiError("The answer was interrupted. Try again.");
    } catch (failure) {
      setText("");
      if (!controller.signal.aborted) {
        setError(failure instanceof ApiError ? failure.message : "Something went wrong. Try again.");
      }
    }
    setPhase(controller.signal.aborted ? "idle" : "done");
  }

  return (
    <>
      <div className="-mt-20 px-3 pt-3 sm:-mt-23 sm:px-5 sm:pt-5">
        <Stage className={idle ? "" : "h-52"}>
          <div
            className={
              idle
                ? "mx-auto grid w-full max-w-6xl items-center gap-x-10 px-5 pt-24 pb-34 sm:px-8 lg:grid-cols-[1.15fr_1fr] lg:pt-28 lg:pb-34"
                : "sr-only"
            }
          >
            <div className="flex flex-col gap-6">
              <h1 className="display text-[clamp(2.9rem,7vw,5.75rem)]">
                Answers you
                <br />
                can check.
              </h1>
              <p className="max-w-[46ch] text-pretty text-white/90 sm:text-xl">
                Verity RAG answers questions from long, messy documents and marks the lines each
                answer comes from. If the documents don&apos;t cover a question, it says so.
              </p>
            </div>
            {idle && figure}
          </div>
        </Stage>
      </div>

      <div className="relative mx-auto -mt-22 flex w-full max-w-4xl flex-col gap-5 px-5 sm:px-8">
        <form
          className="flex flex-col gap-2 rounded-[1.75rem] border bg-card p-3 shadow-2xl shadow-black/20 transition-colors focus-within:border-ring"
          onSubmit={(event) => {
            event.preventDefault();
            submit(question);
          }}
        >
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <p id="question-scope" className="flex items-center gap-2 px-3 pt-1 text-sm">
            <span className="rounded-full bg-good/15 px-2.5 py-0.5 font-medium text-good">
              Live demo
            </span>
            {DEMO}, {DOCUMENTS} documents
          </p>
          <Textarea
            ref={box}
            id="question"
            name="question"
            value={question}
            maxLength={MAX_CHARS}
            rows={idle ? 2 : 1}
            placeholder="Ask about pay, leave, gratuity or notice"
            aria-describedby="question-scope question-hint"
            onFocus={() => {
              if (!woken.current) wake();
              woken.current = true;
            }}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                submit(question);
              }
            }}
            className={`resize-none border-0 px-3 text-lg focus-visible:ring-0 md:text-lg dark:bg-transparent ${idle ? "min-h-18" : "min-h-10"}`}
          />
          <div className="flex items-center justify-between gap-3 pl-3">
            <p id="question-hint" className="text-sm text-muted-foreground">
              Don&apos;t enter personal information.
            </p>
            {busy ? (
              <Button
                type="button"
                size="lg"
                variant="outline"
                onClick={() => running.current?.abort()}
              >
                Stop
              </Button>
            ) : (
              <Button type="submit" size="lg" disabled={!question.trim()}>
                Ask
                <ArrowUp aria-hidden />
              </Button>
            )}
          </div>
        </form>
        {idle && (
          <section aria-label="Example questions" className="flex flex-wrap justify-center gap-2">
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                className="rounded-full border bg-card px-4 py-2 text-left text-sm transition-colors outline-none hover:border-search hover:text-search focus-visible:ring-3 focus-visible:ring-ring"
                onClick={() => {
                  setQuestion(example);
                  submit(example);
                }}
              >
                {example}
              </button>
            ))}
          </section>
        )}
      </div>

      {idle && children}

      {!idle && (
        <section
          ref={answer}
          aria-label="Answer"
          aria-busy={busy}
          className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 pt-14 pb-24 sm:px-6"
        >
          <h2 className="display max-w-[24ch] text-3xl sm:text-5xl">
            {asked}
          </h2>
          {busy && <Progress step={phase === "searching" ? 0 : text ? 2 : 1} />}
          {error && (
            <p role="alert" className="max-w-3xl rounded-2xl border border-destructive/50 bg-card p-5">
              {error}
            </p>
          )}
          {!error && (text || result) && meta && (
            <Answer
              text={text}
              sources={meta.sources}
              result={result}
              onOpen={setOpen}
              onReset={reset}
            />
          )}
        </section>
      )}

      <CitationViewer source={open} onClose={() => setOpen(null)} />
    </>
  );
}
