import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Privacy: Verity RAG" };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="font-serif text-2xl">{title}</h2>
      {children}
    </section>
  );
}

export default function Privacy() {
  return (
    <article className="flex flex-col gap-8">
      <h1 className="font-serif text-4xl">Privacy</h1>
      <p>
        You are talking to an AI system. It has no accounts and sets no cookies. Please don&apos;t
        enter names, contact details or anything else that identifies you or someone else.
      </p>
      <Section title="What is stored">
        <ul className="flex list-disc flex-col gap-2 pl-5">
          <li>
            Your question and the answer. Email addresses, phone numbers and national identity card
            numbers are replaced first. Names aren&apos;t detected, so leave them out.
          </li>
          <li>Your rating and comment, if you give one.</li>
          <li>Technical records of each request, such as how long it took.</li>
        </ul>
        <p>
          The app uses your IP address to limit how many questions one person can ask, and only
          keeps it in memory. The hosting providers may log it for their own security.
        </p>
      </Section>
      <Section title="How long">
        <p>Questions, answers and ratings are deleted after 30 days.</p>
      </Section>
      <Section title="Who else receives it">
        <p>
          Your question and the passages found for it are sent to Groq, which runs the language
          model, under{" "}
          <a className="underline underline-offset-4" href="https://console.groq.com/docs/your-data">
            its data terms
          </a>
          . Groq doesn&apos;t keep them by default, but may log them for a limited time to
          investigate faults or abuse. The app runs on Google Cloud and Vercel and stores its data
          with Supabase. Its technical records go to Langfuse, without your question or the answer.
        </p>
      </Section>
      <Section title="How ratings are used">
        <p>
          Answers rated as unhelpful may be reviewed, and the question may be added to the
          project&apos;s public test questions after it is anonymized.
        </p>
      </Section>
      <Section title="Deleting an answer">
        <p>
          Every answer has an ID, under &quot;About this answer&quot;. To have an answer deleted
          sooner, send its ID to the maintainer through{" "}
          <a
            className="underline underline-offset-4"
            href="https://github.com/dileepadev/verity-rag/issues"
          >
            the project&apos;s issues
          </a>
          . Include only the ID, because issues are public.
        </p>
      </Section>
    </article>
  );
}
