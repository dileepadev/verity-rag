import type { CSSProperties } from "react";

import { PAGES } from "@/lib/site";

// Where the served pipeline (configs/experiments/serving.yaml) looks for "What is the
// national minimum wage in 2026?", measured on the 64 documents on 2026-12-26. Pages are
// counted from 0, through the documents in the order of corpus/sources.yaml.
const FOUND = [
  47, 123, 124, 125, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 141, 150,
  151, 152, 153, 172, 173, 205, 206, 218, 219, 220, 221, 222, 223, 224, 225, 226, 227, 228, 229,
  422, 601, 650, 651, 652, 653, 654, 659, 660, 661, 693, 694, 695, 700, 701, 702, 726, 727, 728,
  730, 731, 734, 735, 736, 737, 738, 745, 746, 749, 750, 753, 758, 759, 760, 761,
];
const KEPT = [701, 702, 726, 727, 728, 734, 735, 736, 737, 738];
const CITED = 735;

const LEGEND = [
  { color: "var(--search)", text: `${FOUND.length} pages match` },
  { color: "var(--rank)", text: `${KEPT.length} go to the writer` },
  { color: "var(--marker)", text: "1 is cited" },
];

/** Every page of the documents, and the ones an example question comes down to. */
export function PageWall() {
  return (
    <div className="flex flex-col gap-5">
      <Wall columns={58} className="max-sm:hidden" />
      <Wall columns={26} className="sm:hidden" />
      <ul className="flex flex-wrap gap-x-6 gap-y-2 text-sm font-medium">
        {LEGEND.map(({ color, text }) => (
          <li key={text} className="flex items-center gap-2">
            <span aria-hidden className="h-4 w-3 rounded-[2px]" style={{ background: color }} />
            {text}
          </li>
        ))}
      </ul>
    </div>
  );
}

const CELL = { width: 10, height: 13.4 };
const PAGE = { width: 7.2, height: 10.2, rx: 1 };

function Wall({ columns, className }: { columns: number; className: string }) {
  const rows = Math.ceil(PAGES / columns);
  const last = PAGES % columns; // pages in the last row, if it isn't full
  const id = `pages-${columns}`;
  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${columns * CELL.width - 2.8} ${rows * CELL.height - 3.2}`}
      className={`w-full ${className}`}
    >
      <pattern id={id} patternUnits="userSpaceOnUse" {...CELL}>
        <rect {...PAGE} className="fill-foreground/12" />
      </pattern>
      <rect
        width="100%"
        height={Math.floor(PAGES / columns) * CELL.height}
        fill={`url(#${id})`}
      />
      <rect
        y={(rows - 1) * CELL.height}
        width={last * CELL.width}
        height={CELL.height}
        fill={`url(#${id})`}
      />
      {FOUND.map((page, index) => (
        <rect
          key={page}
          {...PAGE}
          x={(page % columns) * CELL.width}
          y={Math.floor(page / columns) * CELL.height}
          className="lit"
          style={{ "--i": index, fill: color(page) } as CSSProperties}
        />
      ))}
    </svg>
  );
}

function color(page: number): string {
  if (page === CITED) return "var(--marker)";
  return KEPT.includes(page) ? "var(--rank)" : "var(--search)";
}
