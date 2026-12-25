import { ListFilter, PenLine, Search, ShieldCheck } from "lucide-react";

/** The steps of an answer, each with its colour. */
export const STEPS = [
  {
    icon: Search,
    title: "Search",
    text: "Your question is matched against every section, by meaning and by keyword.",
    color: "var(--search)",
  },
  {
    icon: ListFilter,
    title: "Rank",
    text: "A second model reorders the best matches. If they are all weak, it stops here and says so.",
    color: "var(--rank)",
  },
  {
    icon: PenLine,
    title: "Write",
    text: "A language model answers from those passages only, and cites one after every claim.",
    color: "var(--write)",
  },
  {
    icon: ShieldCheck,
    title: "Check",
    text: "Another model compares each sentence with the passage it cites. An answer that fails is withdrawn.",
    color: "var(--good)",
  },
];

/** The steps as a plain list. The home page shows them as tiles. */
export function HowItWorks() {
  return (
    <ol className="grid gap-px overflow-hidden rounded-3xl border bg-border sm:grid-cols-2">
      {STEPS.map(({ icon: Icon, title, text, color }, index) => (
        <li key={title} className="flex flex-col gap-2 bg-card p-6">
          <h3 className="flex items-center gap-2.5 text-lg font-semibold text-foreground">
            <Icon aria-hidden className="size-5" style={{ color }} />
            {index + 1}. {title}
          </h3>
          <p className="text-muted-foreground">{text}</p>
        </li>
      ))}
    </ol>
  );
}
