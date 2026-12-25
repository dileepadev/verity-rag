/** What the app does, in one picture: an answer, and the marked lines it comes from. The
 * text is section 2 of the Act. */
export function StatutePage() {
  return (
    <figure className="flex flex-col">
      <div className="rounded-md bg-paper p-6 font-serif text-[0.9rem] leading-relaxed text-paper-ink shadow-2xl shadow-black/40">
        <p className="mb-4 text-center text-xs tracking-wide">
          National Minimum Wage of Workers (Amendment) Act, No. 11 of 2025
        </p>
        <p className="mb-3">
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
          , and the national minimum daily wage of a worker shall be one thousand two hundred
          rupees.
        </p>
      </div>
      <figcaption className="relative z-10 -mt-4 ml-8 rounded-lg bg-primary p-4 text-sm text-primary-foreground shadow-xl shadow-black/30 lg:-mr-4">
        <span className="block opacity-85">What is the minimum wage in 2026?</span>
        <span className="mt-1 block font-serif text-base">
          Rs 30,000 a month from 1 January 2026{" "}
          <span className="rounded bg-marker px-1.5 py-0.5 font-sans text-xs font-medium text-marker-foreground">
            S1
          </span>
        </span>
      </figcaption>
    </figure>
  );
}
