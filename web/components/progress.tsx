import { useEffect, useState } from "react";

const STEPS = ["Searching the documents", "Reading the passages", "Writing and checking the answer"];
const SLOW_MS = 12_000; // a search takes about 4 seconds when the service is awake

/** Where a question is on its way to an answer. */
export function Progress({ step }: { step: 0 | 1 | 2 }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (step !== 0) return;
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, [step]);

  return (
    <div className="flex flex-col gap-3 text-sm">
      <div aria-hidden className="grid max-w-3xl gap-3 sm:grid-cols-3">
        {STEPS.map((label, index) => (
          <span
            key={label}
            className={`flex flex-col gap-2 ${index === step ? "font-medium" : "text-muted-foreground"}`}
          >
            <span
              className={`h-1.5 rounded-full ${index < step ? "bg-good" : index === step ? "working" : "bg-foreground/12"}`}
            />
            {label}
          </span>
        ))}
      </div>
      <p role="status">
        <span className="sr-only">{STEPS[step]}. </span>
        {slow && step === 0 && (
          <span className="text-muted-foreground">
            The service sleeps when nobody uses it, and is starting up. The first answer can take a
            minute or two.
          </span>
        )}
      </p>
    </div>
  );
}
