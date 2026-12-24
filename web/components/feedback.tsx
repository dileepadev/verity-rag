"use client";

import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, sendFeedback } from "@/lib/api";
import type { FeedbackReason } from "@/lib/types";

const REASONS: { value: FeedbackReason; label: string; when: "answer" | "abstained" | "both" }[] = [
  { value: "wrong", label: "It's wrong", when: "answer" },
  { value: "missing_citation", label: "A citation is missing", when: "answer" },
  { value: "should_have_refused", label: "It shouldn't have answered", when: "answer" },
  { value: "should_have_answered", label: "It should have answered", when: "abstained" },
  { value: "other", label: "Something else", when: "both" },
];

export function Feedback({ traceId, abstained = false }: { traceId: string; abstained?: boolean }) {
  const [state, setState] = useState<"ask" | "why" | "sent">("ask");
  const [reason, setReason] = useState<FeedbackReason | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function send(rating: "up" | "down") {
    setSending(true);
    setError("");
    try {
      await sendFeedback({
        trace_id: traceId,
        rating,
        ...(rating === "down" && reason ? { reason } : {}),
        ...(rating === "down" && comment.trim() ? { comment: comment.trim() } : {}),
      });
      setState("sent");
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Your rating wasn't saved.");
    }
    setSending(false);
  }

  if (state === "sent") {
    return <p role="status">Thanks. Your rating is saved.</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span id={`rate-${traceId}`} className="text-sm">
          Was this helpful?
        </span>
        <div role="group" aria-labelledby={`rate-${traceId}`} className="flex gap-1">
          <Button variant="outline" size="icon" aria-label="Yes" disabled={sending} onClick={() => send("up")}>
            <ThumbsUp />
          </Button>
          <Button
            variant="outline"
            size="icon"
            aria-label="No"
            aria-expanded={state === "why"}
            disabled={sending}
            onClick={() => setState("why")}
          >
            <ThumbsDown />
          </Button>
        </div>
      </div>
      {state === "why" && (
        <form
          className="flex flex-col gap-3 rounded-lg border bg-card p-4"
          onSubmit={(event) => {
            event.preventDefault();
            send("down");
          }}
        >
          <fieldset className="flex flex-col gap-2 text-sm">
            <legend className="mb-2 font-medium">What went wrong? (optional)</legend>
            {REASONS.filter(({ when }) => when === "both" || (when === "abstained") === abstained).map(
              ({ value, label }) => (
                <label key={value} className="flex min-h-6 items-center gap-2">
                  <input
                    type="radio"
                    name={`reason-${traceId}`}
                    value={value}
                    checked={reason === value}
                    onChange={() => setReason(value)}
                    className="size-4 accent-foreground"
                  />
                  {label}
                </label>
              ),
            )}
          </fieldset>
          <label className="flex flex-col gap-1.5 text-sm">
            Comment (optional, no personal information)
            <Textarea
              value={comment}
              maxLength={500}
              rows={2}
              onChange={(event) => setComment(event.target.value)}
            />
          </label>
          <Button type="submit" className="self-start" disabled={sending}>
            Send
          </Button>
        </form>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
