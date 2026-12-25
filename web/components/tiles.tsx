import { ArrowDown, ArrowUp, Ban, Minus } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { STEPS } from "@/components/how-it-works";
import { PageWall } from "@/components/page-wall";

const [SEARCH, RANK, WRITE, CHECK] = STEPS;

/** How an answer is made, shown with one real question. */
export function Tiles() {
  return (
    <ol className="grid gap-4 sm:gap-5 lg:grid-cols-6">
      <Tile {...SEARCH} className="lg:col-span-4">
        <PageWall />
      </Tile>
      <Tile {...RANK} className="lg:col-span-2">
        <Ranking />
      </Tile>
      <Tile {...WRITE} className="lg:col-span-2">
        <Writing />
      </Tile>
      <Tile {...CHECK} className="lg:col-span-2">
        <Checking />
      </Tile>
      <Tile
        icon={Ban}
        title="Or no answer"
        text="If the documents don't cover it, you get the closest sections instead of a guess."
        color="var(--muted-foreground)"
        className="lg:col-span-2"
      >
        <div className="flex flex-col gap-3">
          <p className="ml-6 rounded-2xl rounded-br-md bg-foreground px-4 py-3 text-background">
            How much notice must my landlord give me?
          </p>
          <p className="mr-6 rounded-2xl rounded-bl-md border bg-card px-4 py-3">
            The documents here don&apos;t clearly answer this.
          </p>
        </div>
      </Tile>
    </ol>
  );
}

type TileProps = Pick<(typeof STEPS)[number], "icon" | "title" | "text" | "color"> & {
  className: string;
  children: ReactNode;
};

function Tile({ icon: Icon, title, text, color, className, children }: TileProps) {
  return (
    <li
      style={{ "--step": color } as CSSProperties}
      className={`tile flex min-w-0 flex-col justify-between gap-8 rounded-[2rem] border bg-[color-mix(in_oklab,var(--step)_var(--tint),var(--card))] p-6 sm:p-8 ${className}`}
    >
      <div className="flex max-w-md flex-col gap-2">
        <h3 className="flex items-center gap-2.5 font-heading text-2xl font-semibold tracking-tight">
          <Icon aria-hidden className="size-6 text-(--step)" />
          {title}
        </h3>
        <p className="text-muted-foreground">{text}</p>
      </div>
      {children}
    </li>
  );
}

// Four of the 20 passages the served pipeline ranks for the question on the page wall, with
// the place each had after the search and has after ranking (measured on 2026-12-25).
const PASSAGES = [
  { name: "2025 Act, sections 1 to 2", was: 1, now: 1 },
  { name: "2021 Act, sections 1 to 3", was: 3, now: 2 },
  { name: "2025 Act, section 3", was: 4, now: 3 },
  { name: "2025 Act, sections 4 to 6", was: 2, now: 6 },
];

function Ranking() {
  const before = [...PASSAGES].sort((a, b) => a.was - b.was);
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {PASSAGES.map((passage, index) => {
        const Moved = passage.now < passage.was ? ArrowUp : passage.now > passage.was ? ArrowDown : Minus;
        return (
          <li
            key={passage.name}
            style={{ "--from": before.indexOf(passage) - index } as CSSProperties}
            className="moved flex h-13 items-center gap-3 rounded-2xl border bg-card px-4"
          >
            <span className="w-4 font-heading text-xl font-semibold tabular-nums">{passage.now}</span>
            <span className="flex min-w-0 flex-col leading-tight">
              <span className="truncate font-medium">{passage.name}</span>
              <span className="flex items-center gap-1 text-muted-foreground">
                <Moved aria-hidden className="size-3.5" />
                was {passage.was}
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

const ANSWER = "The national minimum monthly wage from 1 January 2026 is 30,000 rupees";

function Writing() {
  return (
    <p className="font-heading text-2xl leading-snug font-medium tracking-tight">
      {ANSWER.split(" ").map((word, index) => (
        <span key={index} className="word" style={{ "--i": index } as CSSProperties}>
          {word}{" "}
        </span>
      ))}
      <span
        className="word rounded bg-marker px-1.5 py-0.5 align-middle text-sm text-marker-foreground"
        style={{ "--i": ANSWER.split(" ").length } as CSSProperties}
      >
        S1
      </span>
    </p>
  );
}

function Checking() {
  return (
    <div className="flex items-center gap-5">
      <svg aria-hidden viewBox="0 0 80 80" className="w-20 shrink-0 fill-none stroke-(--step)">
        <circle cx="40" cy="40" r="35" strokeWidth="6" className="opacity-25" />
        <circle
          cx="40"
          cy="40"
          r="35"
          strokeWidth="6"
          strokeLinecap="round"
          pathLength={1}
          strokeDasharray={1}
          transform="rotate(-90 40 40)"
          className="tick"
        />
        <path
          d="M26 41 36 51 55 30"
          strokeWidth="6"
          strokeLinecap="round"
          strokeLinejoin="round"
          pathLength={1}
          strokeDasharray={1}
          className="tick"
        />
      </svg>
      <p className="font-heading text-2xl leading-snug font-medium tracking-tight">
        1 of 1 cited sentence supported
      </p>
    </div>
  );
}
