import { Check } from "lucide-react";
import type { CSSProperties } from "react";

const depth = (i: number) => ({ "--i": i }) as CSSProperties;

/** What the app does, in one picture: the page an answer comes from, pulled out of the pile.
 * The text on it is section 2 of the Act. */
export function PageStack() {
  return (
    <figure className="scene px-6 pt-13 sm:px-10 lg:px-0 lg:pt-10 lg:pr-16">
      <div className="stack relative mx-auto max-w-md">
        {[4, 3, 2, 1].map((i) => (
          <div key={i} aria-hidden className="sheet absolute inset-0" style={depth(i)} />
        ))}
        <div
          className="sheet relative px-6 pt-6 pb-16 font-serif text-[0.8rem] leading-relaxed sm:px-8 sm:text-sm"
          style={depth(0)}
        >
          <p className="mb-4 text-center text-xs text-balance max-lg:hidden">
            National Minimum Wage of Workers (Amendment) Act, No. 11 of 2025
          </p>
          <p className="mb-3 max-lg:hidden">
            (a) For the period commencing on April 1, 2025 and ending on December 31, 2025, the
            national minimum monthly wage for all workers in any industry or service shall be
            twenty-seven thousand rupees…
          </p>
          <p>
            (b){" "}
            <span className="marked">
              With effect from January 1, 2026, the national minimum monthly wage for all workers in
              any industry or service shall be thirty thousand rupees
            </span>
            <span className="max-lg:hidden">
              , and the national minimum daily wage of a worker shall be one thousand two hundred
              rupees.
            </span>
            <span className="lg:hidden">…</span>
          </p>
        </div>
        <figcaption
          className="pop absolute -bottom-10 -left-3 flex flex-col gap-1 rounded-2xl bg-card px-5 py-4 text-card-foreground shadow-2xl shadow-black/40 sm:-left-14"
          style={{ transform: "translateZ(5rem)" }}
        >
          <span className="font-heading text-xl font-semibold tracking-tight">
            Rs 30,000 a month{" "}
            <span className="rounded bg-marker px-1.5 py-0.5 align-middle font-sans text-xs font-medium text-marker-foreground">
              S1
            </span>
          </span>
          <span className="flex items-center gap-1.5 text-sm text-good">
            <Check aria-hidden className="size-4" />
            The cited lines support this
          </span>
        </figcaption>
      </div>
    </figure>
  );
}
