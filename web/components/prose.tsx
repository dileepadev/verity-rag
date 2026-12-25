import type { ReactNode } from "react";

import { Stage } from "@/components/stage";

/** A page of text. */
export function Prose({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="-mt-20 flex flex-col gap-16 p-3 pb-28 sm:-mt-23 sm:p-5 sm:pb-36">
      <Stage>
        <h1 className="display mx-auto w-full max-w-3xl px-5 pt-36 pb-14 text-5xl sm:pt-44 sm:pb-20 sm:text-7xl">
          {title}
        </h1>
      </Stage>
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-16 px-2 sm:px-5">{children}</div>
    </article>
  );
}

export function Section({
  title,
  id,
  children,
}: {
  title: string;
  id?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className="flex flex-col gap-5 leading-relaxed">
      <h2 className="font-heading text-3xl font-semibold tracking-tight text-balance">{title}</h2>
      {children}
    </section>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      className="rounded font-medium text-foreground underline decoration-search decoration-2 underline-offset-4 transition-colors outline-none hover:text-search focus-visible:ring-3 focus-visible:ring-ring"
    >
      {children}
    </a>
  );
}
