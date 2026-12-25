import { pageRange } from "@/lib/citations";
import { snippet } from "@/lib/format";
import type { Source } from "@/lib/types";

/** Passages as a list; each one opens its page. `labelled` shows the label answers cite. */
export function Passages({
  sources,
  onOpen,
  labelled = false,
}: {
  sources: Source[];
  onOpen: (source: Source) => void;
  labelled?: boolean;
}) {
  return (
    <ul className="flex flex-col gap-3">
      {sources.map((source) => (
        <li key={source.chunk_id}>
          <button
            type="button"
            onClick={() => onOpen(source)}
            className="w-full rounded-3xl border bg-card p-5 text-left transition-colors outline-none hover:border-search focus-visible:ring-3 focus-visible:ring-ring"
          >
            <span className="block font-medium">
              {labelled && (
                <span className="mr-2 rounded bg-marker px-1.5 py-0.5 text-sm text-marker-foreground">
                  {source.id}
                </span>
              )}
              {source.document}
            </span>
            <span className="mt-1 block text-sm text-muted-foreground">
              {source.section ? `${source.section}, ` : ""}
              {pageRange(source.page_start, source.page_end)}
            </span>
            <span className="mt-3 line-clamp-3 text-sm leading-relaxed text-foreground/85">
              {snippet(source.text)}
            </span>
            {labelled && (
              <span className="mt-2 block text-sm text-muted-foreground">
                {source.effective_date
                  ? `In effect from ${source.effective_date}`
                  : "Effective date not stated in the document"}
              </span>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
