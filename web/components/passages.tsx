import { pageRange } from "@/lib/citations";
import type { Source } from "@/lib/types";

/** Passages as a list; each one opens its page. */
export function Passages({
  sources,
  onOpen,
}: {
  sources: Source[];
  onOpen: (source: Source) => void;
}) {
  return (
    <ul className="flex flex-col gap-2">
      {sources.map((source) => (
        <li key={source.chunk_id}>
          <button
            type="button"
            onClick={() => onOpen(source)}
            className="w-full rounded-lg border bg-card p-4 text-left outline-none hover:border-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="block font-medium">{source.document}</span>
            <span className="block text-sm text-muted-foreground">
              {source.section ? `${source.section}, ` : ""}
              {pageRange(source.page_start, source.page_end)}
            </span>
            <span className="mt-2 line-clamp-2 text-sm">{source.text}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
