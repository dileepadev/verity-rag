import { Check, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";

const STEPS = ["Searching the law", "Reading the passages", "Writing and checking the answer"];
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
      <div aria-hidden className="flex flex-wrap gap-x-6 gap-y-2">
        {STEPS.map((label, index) => (
          <span
            key={label}
            className={`flex items-center gap-2 ${index === step ? "font-medium" : "text-muted-foreground"}`}
          >
            {index < step && <Check className="size-4 text-good" />}
            {index === step && (
              <LoaderCircle className="size-4 animate-spin text-primary motion-reduce:animate-none" />
            )}
            {index > step && <span className="mx-1 size-2 rounded-full border border-input" />}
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
