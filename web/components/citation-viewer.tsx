"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { ApiError, pageImage } from "@/lib/api";
import { pageRange } from "@/lib/citations";
import type { PageImage, Source } from "@/lib/types";

/** The page a passage is on, with the passage marked. */
export function CitationViewer({ source, onClose }: { source: Source | null; onClose: () => void }) {
  // Keep the last source while the panel slides out.
  const [shown, setShown] = useState<Source | null>(source);
  if (source && source !== shown) setShown(source);
  return (
    <Sheet open={source !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full! gap-0 overflow-y-auto sm:max-w-2xl!">
        {shown && <Viewer key={shown.chunk_id} source={shown} />}
      </SheetContent>
    </Sheet>
  );
}

function Viewer({ source }: { source: Source }) {
  const [page, setPage] = useState(source.page_start);
  return (
    <>
      <SheetHeader className="pr-12">
        <SheetTitle className="font-heading text-xl font-semibold tracking-tight">{source.document}</SheetTitle>
        <SheetDescription>
          {source.section ? `${source.section}, ` : ""}
          {pageRange(source.page_start, source.page_end)}
          {source.effective_date ? `. In effect from ${source.effective_date}` : ""}
        </SheetDescription>
      </SheetHeader>
      <div className="flex flex-col gap-4 p-4 pt-0">
        {source.page_end > source.page_start && (
          <nav aria-label="Pages of this passage" className="flex items-center gap-2">
            <Button
              variant="outline"
              size="icon"
              aria-label="Previous page"
              disabled={page === source.page_start}
              onClick={() => setPage(page - 1)}
            >
              <ChevronLeft />
            </Button>
            <span className="text-sm">Page {page}</span>
            <Button
              variant="outline"
              size="icon"
              aria-label="Next page"
              disabled={page === source.page_end}
              onClick={() => setPage(page + 1)}
            >
              <ChevronRight />
            </Button>
          </nav>
        )}
        <MarkedPage key={page} source={source} page={page} />
        <section aria-label="Text of the passage">
          <h3 className="mb-1 font-medium">Text of the passage</h3>
          <p className="whitespace-pre-line">{source.text}</p>
        </section>
        {source.url && (
          <a
            href={`${source.url}#page=${page}`}
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-4"
          >
            Open the official document
          </a>
        )}
      </div>
    </>
  );
}

function MarkedPage({ source, page }: { source: Source; page: number }) {
  const [image, setImage] = useState<PageImage | null>(null);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    pageImage(source.document_id, page).then(
      (found) => current && setImage(found),
      (failure) =>
        current &&
        setError(failure instanceof ApiError ? failure.message : "The page image didn't load."),
    );
    return () => {
      current = false;
    };
  }, [source.document_id, page]);

  if (error) return <p role="alert">{error}</p>;
  const boxes = source.boxes.filter((box) => box.page === page);
  return (
    <figure className="relative min-h-64 overflow-hidden rounded-lg border bg-white">
      {image && (
        // Signed links change on every request, so there is nothing for next/image to cache.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={image.url}
          alt={`Page ${page} of ${source.document}`}
          className="block w-full"
          onLoad={({ currentTarget }) =>
            setSize({ width: currentTarget.naturalWidth, height: currentTarget.naturalHeight })
          }
          onError={() => setError("The page image didn't load.")}
        />
      )}
      {image && size && (
        // Boxes are in PDF points; the image has `scale` pixels per point.
        <svg
          aria-hidden
          data-testid="highlight"
          viewBox={`0 0 ${size.width / image.scale} ${size.height / image.scale}`}
          className="absolute inset-0 size-full mix-blend-multiply"
        >
          {boxes.map((box, index) => (
            <rect
              key={index}
              x={box.x0 - 2}
              y={box.y0 - 2}
              width={box.x1 - box.x0 + 4}
              height={box.y1 - box.y0 + 4}
              rx={2}
              fill="var(--marker-on-paper)"
            />
          ))}
        </svg>
      )}
      {!size && (
        <p role="status" className="absolute inset-0 p-4 text-sm text-neutral-600">
          Loading page {page}.
        </p>
      )}
    </figure>
  );
}
