import Link from "next/link";

import { Ask } from "@/components/ask";
import { HowItWorks } from "@/components/how-it-works";
import { StatutePage } from "@/components/statute-page";
import { DOCUMENTS, PAGES } from "@/lib/site";

const LINK =
  "rounded font-medium text-primary underline underline-offset-4 outline-none focus-visible:ring-3 focus-visible:ring-ring";

export default function Home() {
  return (
    <Ask figure={<StatutePage />}>
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-16 px-4 py-16">
        <section className="flex flex-col gap-8">
          <h2 className="font-serif text-3xl text-balance">How an answer is made</h2>
          <HowItWorks />
        </section>
        <div className="grid gap-x-16 gap-y-12 md:grid-cols-2">
          <section className="flex flex-col gap-4">
            <h2 className="font-serif text-3xl text-balance">What it has read</h2>
            <p>
              {DOCUMENTS} Acts, ordinances and regulations, {PAGES} pages in all: wages, working
              hours, leave, maternity, gratuity, provident funds, workplace safety, unions and
              ending employment.
            </p>
            <p>
              Questions about anything else, such as rent or tax, should get no answer. Try the last
              example to see that happen.
            </p>
            <p>
              <Link href="/about#documents" className={LINK}>
                See what is covered
              </Link>
            </p>
          </section>
          <section className="flex flex-col gap-4">
            <h2 className="font-serif text-3xl text-balance">Where it falls short</h2>
            <p>
              It can still get a condition wrong or leave one out, so open the citation and read the
              passage before you rely on an answer.
            </p>
            <p>
              It runs on free plans: about 30 written answers a day for everyone together, and a slow
              first answer after a quiet spell.
            </p>
            <p>
              <Link href="/about#limits" className={LINK}>
                See its limits and test results
              </Link>
            </p>
          </section>
        </div>
      </div>
    </Ask>
  );
}
