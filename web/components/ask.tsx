"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { Answer } from "@/components/answer";
import { CitationViewer } from "@/components/citation-viewer";
import { Progress } from "@/components/progress";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, ask, wake } from "@/lib/api";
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
      <div className="bg-band text-band-foreground">
        <div
          className={`mx-auto grid w-full max-w-6xl items-center gap-x-16 gap-y-10 px-4 ${idle ? "pt-8 pb-14 lg:grid-cols-[minmax(0,1fr)_25rem] lg:pt-14 lg:pb-20" : "pt-2 pb-8"}`}
        >
          <div className="flex min-w-0 flex-col gap-6">
            <div className={idle ? "flex flex-col gap-4" : "sr-only"}>
              <h1 className="font-serif text-4xl text-balance sm:text-5xl">
                Ask Sri Lanka&apos;s labour law
              </h1>
              <p className="max-w-[55ch] text-lg text-band-muted">
                Every answer cites the page of the Act it comes from. If the documents don&apos;t
                cover your question, you get the closest sections instead of a guess.
              </p>
            </div>
            <form
              className="flex flex-col gap-2 rounded-xl bg-card p-4 text-card-foreground shadow-lg shadow-black/20"
              onSubmit={(event) => {
                event.preventDefault();
                submit(question);
              }}
            >
              <label htmlFor="question" className="text-sm font-medium">
                Your question
              </label>
              <Textarea
                ref={box}
                id="question"
                name="question"
                value={question}
                maxLength={MAX_CHARS}
                rows={idle ? 3 : 1}
                placeholder="For example: how many days of annual leave do I get?"
                aria-describedby="question-hint"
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
                className={`text-base md:text-base ${idle ? "min-h-24" : "min-h-10"}`}
              />
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p id="question-hint" className="text-sm text-muted-foreground">
                  Don&apos;t enter personal information.
                </p>
                {busy ? (
                  <Button
                    type="button"
                    size="lg"
                    variant="outline"
                    className="px-5"
                    onClick={() => running.current?.abort()}
                  >
                    Stop
                  </Button>
                ) : (
                  <Button type="submit" size="lg" className="px-5" disabled={!question.trim()}>
                    Ask
                  </Button>
                )}
              </div>
            </form>
            {idle && (
              <section aria-label="Example questions" className="flex flex-wrap gap-2">
                {EXAMPLES.map((example) => (
                  <button
                    key={example}
                    type="button"
                    className="rounded-lg border border-band-foreground/30 px-3 py-2 text-left text-sm transition-colors outline-none hover:bg-band-foreground/10 focus-visible:ring-3 focus-visible:ring-ring"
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
          {idle && figure}
        </div>
      </div>

      {idle && children}

      {!idle && (
        <section
          ref={answer}
          aria-label="Answer"
          aria-busy={busy}
          className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-10"
        >
          <h2 className="max-w-[40ch] font-serif text-3xl text-balance">{asked}</h2>
          {busy && <Progress step={phase === "searching" ? 0 : text ? 2 : 1} />}
          {error && (
            <p role="alert" className="max-w-3xl rounded-lg border border-destructive/50 bg-card p-4">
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
