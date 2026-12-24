"use client";

import { useEffect, useRef, useState } from "react";

import { Answer } from "@/components/answer";
import { CitationViewer } from "@/components/citation-viewer";
import { Passages } from "@/components/passages";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, ask } from "@/lib/api";
import type { Done, Meta, Source } from "@/lib/types";

const MAX_CHARS = 1000; // the API's limit
const EXAMPLES = [
  "What is the national minimum wage in 2026?",
  "How is overtime paid to shop and office employees?",
  "When does an employer have to pay gratuity?",
];

type Phase = "idle" | "searching" | "writing" | "done";

export function Ask() {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [text, setText] = useState("");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [result, setResult] = useState<Done | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<Source | null>(null);
  const running = useRef<AbortController | null>(null);

  useEffect(() => () => running.current?.abort(), []);

  const busy = phase === "searching" || phase === "writing";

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
      <form
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          submit(question);
        }}
      >
        <label htmlFor="question" className="font-medium">
          Your question
        </label>
        <Textarea
          id="question"
          name="question"
          value={question}
          maxLength={MAX_CHARS}
          rows={3}
          placeholder="For example: how many days of annual leave do I get?"
          aria-describedby="question-hint"
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit(question);
            }
          }}
          className="bg-card text-base"
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p id="question-hint" className="text-sm text-muted-foreground">
            Don&apos;t enter personal information.
          </p>
          {busy ? (
            <Button type="button" variant="outline" onClick={() => running.current?.abort()}>
              Stop
            </Button>
          ) : (
            <Button type="submit" disabled={!question.trim()}>
              Ask
            </Button>
          )}
        </div>
      </form>

      {phase === "idle" && (
        <section aria-label="Example questions" className="flex flex-col items-start gap-2">
          {EXAMPLES.map((example) => (
            <Button
              key={example}
              variant="outline"
              className="h-auto max-w-full py-2 text-left whitespace-normal"
              onClick={() => {
                setQuestion(example);
                submit(example);
              }}
            >
              {example}
            </Button>
          ))}
        </section>
      )}

      {phase !== "idle" && (
        <section aria-label="Answer" aria-busy={busy} className="flex flex-col gap-5">
          <h2 className="font-serif text-2xl text-balance">{asked}</h2>
          <p role="status" className="text-sm text-muted-foreground empty:hidden">
            {phase === "searching" && "Searching the law. This can take up to half a minute."}
            {phase === "writing" && !text && "Reading the passages."}
          </p>
          {error && (
            <p role="alert" className="rounded-lg border border-destructive/40 bg-card p-4">
              {error}
            </p>
          )}
          {!error && (text || result) && meta && (
            <Answer text={text} sources={meta.sources} result={result} onOpen={setOpen} />
          )}
          {result?.mode === "search_only" && (
            <Passages sources={result.sources} onOpen={setOpen} />
          )}
        </section>
      )}

      <CitationViewer source={open} onClose={() => setOpen(null)} />
    </>
  );
}
