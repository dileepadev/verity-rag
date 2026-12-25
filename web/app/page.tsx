import { Plus } from "lucide-react";
import type { ReactNode } from "react";

import { Acts } from "@/components/acts";
import { Ask } from "@/components/ask";
import { PageStack } from "@/components/page-stack";
import { TextLink } from "@/components/prose";
import { Tiles } from "@/components/tiles";
import { DEMO, DOCUMENTS, PAGES, REPO } from "@/lib/site";

const WIDTH = "mx-auto w-full max-w-6xl px-4 sm:px-6";

export default function Home() {
  return (
    <Ask figure={<PageStack />}>
      <div className="flex flex-col gap-28 py-28 sm:gap-40 sm:py-36">
        <section className={`${WIDTH} flex flex-col gap-12`}>
          <div className="flex flex-col gap-5">
            <h2 className="display text-4xl sm:text-6xl">
              {PAGES} pages.
              <br />
              The answer is on one.
            </h2>
            <p className="max-w-[55ch] text-lg text-muted-foreground">
              Every answer takes the same four steps. This is what they did with one question to the
              demo: what is the national minimum wage in 2026?
            </p>
          </div>
          <Tiles />
        </section>

        <section className="flex flex-col gap-10">
          <div className={WIDTH}>
            <h2 className="display text-4xl sm:text-6xl">
              The demo:
              <br />
              {DEMO}
            </h2>
          </div>
          <Acts />
          <div className={WIDTH}>
            <p className="max-w-[62ch] text-lg text-muted-foreground">
              {DOCUMENTS} Acts, ordinances and regulations. They make a hard test: scanned pages, tables,
              formal wording and amendments that change earlier laws. A newer amendment may be
              missing. <TextLink href="/about#documents">See what is covered</TextLink>
            </p>
          </div>
        </section>

        <section className={`${WIDTH} flex flex-col gap-12`}>
          <div className="flex flex-col gap-5">
            <h2 className="display text-4xl sm:text-6xl">Use your own documents</h2>
            <p className="max-w-[62ch] text-lg text-muted-foreground">
              Labour law is only the example. The code is open source, and you can set it up for
              other long documents, such as policies, regulations, handbooks and manuals. So far it
              has been tested only on the demo.
            </p>
          </div>
          <ol className="grid gap-x-10 gap-y-10 md:grid-cols-3">
            <Step number={1} color="text-search" title="List your documents">
              Add a link to each PDF. It reads them, scans included, and keeps every page.
            </Step>
            <Step number={2} color="text-rank" title="Name the subject">
              Change the instructions for the models, and the example questions, from labour law to
              yours.
            </Step>
            <Step number={3} color="text-write" title="Test it">
              Write questions with known answers, measure the results, and set when it should
              decline.
            </Step>
          </ol>
          <p className="text-lg">
            <TextLink href={`${REPO}#use-it-with-your-own-documents`}>
              Read the steps on GitHub
            </TextLink>
          </p>
        </section>

        <section className={`${WIDTH} grid gap-x-16 gap-y-10 lg:grid-cols-[2fr_3fr]`}>
          <h2 className="display text-4xl sm:text-6xl">Before you rely on it</h2>
          <div className="border-b">
            <Question title="Can an answer be wrong?">
              Yes. It can get a condition wrong or leave one out, so open the citation and read the
              lines first. The project publishes its{" "}
              <TextLink href={`${REPO}#results`}>test results</TextLink>, including the targets it
              misses.
            </Question>
            <Question title="Is this legal advice?">
              No. It shows what the documents say. For a decision that matters, ask a lawyer.
            </Question>
            <Question title="Why did it not answer my question?">
              It answers only from the documents it has read. If they don&apos;t cover your
              question, or the check finds too little support, you see the closest sections instead.
            </Question>
            <Question title="How many answers are there in a day?">
              About 30 for everyone together, because it runs on free plans. After that you see the
              matching passages only.
            </Question>
            <Question title="Why is the first answer slow?">
              The service sleeps when nobody uses it. Waking it up can take a minute or two.
            </Question>
            <Question title="What happens to my question?">
              It goes to Groq, which runs the language models, and is stored for 30 days. Email
              addresses, phone numbers and identity card numbers are replaced before it is stored.{" "}
              <TextLink href="/privacy">Read more about privacy</TextLink>
            </Question>
          </div>
        </section>
      </div>
    </Ask>
  );
}

function Step({
  number,
  color,
  title,
  children,
}: {
  number: number;
  color: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <li className="flex flex-col gap-3">
      <span aria-hidden className={`font-heading text-6xl font-semibold ${color}`}>
        {number}
      </span>
      <h3 className="font-heading text-2xl font-semibold tracking-tight">{title}</h3>
      <p className="text-muted-foreground">{children}</p>
    </li>
  );
}

function Question({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group border-t">
      <summary className="flex items-center justify-between gap-6 rounded py-5 font-heading text-xl font-medium tracking-tight outline-none focus-visible:ring-3 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        {title}
        <Plus aria-hidden className="size-5 shrink-0 transition-transform group-open:rotate-45" />
      </summary>
      <p className="max-w-[60ch] pb-6 text-lg text-muted-foreground">{children}</p>
    </details>
  );
}
