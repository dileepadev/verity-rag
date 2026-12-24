import { ListFilter, PenLine, Search, ShieldCheck } from "lucide-react";

const STEPS = [
  {
    icon: Search,
    title: "Search",
    text: "Your question is matched against every section, by meaning and by keyword.",
  },
  {
    icon: ListFilter,
    title: "Rank",
    text: "A second model reorders the best matches. If they are all weak, it stops here and says so.",
  },
  {
    icon: PenLine,
    title: "Write",
    text: "A language model answers from those passages only, and cites one after every claim.",
  },
  {
    icon: ShieldCheck,
    title: "Check",
    text: "Another model compares each sentence with the passage it cites. An answer that fails is withdrawn.",
  },
];

export function HowItWorks({ columns = 4 }: { columns?: 2 | 4 }) {
  return (
    <ol className={`grid gap-8 sm:grid-cols-2 ${columns === 4 ? "lg:grid-cols-4" : ""}`}>
      {STEPS.map(({ icon: Icon, title, text }, index) => (
        <li key={title} className="flex flex-col gap-2 border-t-2 border-primary pt-4">
          <h3 className="flex items-center gap-2 text-lg font-semibold">
            <Icon aria-hidden className="size-5 text-primary" />
            {index + 1}. {title}
          </h3>
          <p className="text-muted-foreground">{text}</p>
        </li>
      ))}
    </ol>
  );
}
