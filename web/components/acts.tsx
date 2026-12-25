import type { CSSProperties } from "react";

const ROWS = [
  "Wages Boards Ordinance · Payment of Gratuity Act · Maternity Benefits Ordinance · Trade Unions Ordinance",
  "Shop and Office Employees Act · Factories Ordinance · Employees' Provident Fund Act · Industrial Disputes Act",
  "National Minimum Wage of Workers Act · Minimum Retirement Age of Workers Act · Employees' Trust Fund Act",
];

/** The names of the main Acts in large type, sliding sideways as the page scrolls. */
export function Acts() {
  return (
    <div className="flex flex-col gap-2 overflow-x-clip py-2 font-heading text-4xl font-semibold tracking-tight whitespace-nowrap sm:text-6xl">
      {ROWS.map((row, index) => (
        <p
          key={row}
          style={
            {
              "--start": index % 2 ? "-45%" : "0%",
              "--end": index % 2 ? "0%" : "-45%",
            } as CSSProperties
          }
          className="drift w-max text-foreground/75 odd:text-foreground/55"
        >
          {row}
        </p>
      ))}
    </div>
  );
}
