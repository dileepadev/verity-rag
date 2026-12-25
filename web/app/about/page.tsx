import type { Metadata } from "next";

import { HowItWorks } from "@/components/how-it-works";
import { Prose, Section, TextLink } from "@/components/prose";
import { DEMO, DOCUMENTS, PAGES, REPO } from "@/lib/site";

export const metadata: Metadata = { title: "About: Verity RAG" };

const TOPICS = [
  {
    name: "Pay",
    documents: "National Minimum Wage of Workers Act, Wages Boards Ordinance, Budgetary Relief Allowance Acts",
  },
  {
    name: "Shops and offices",
    documents: "Shop and Office Employees Act: hours, overtime, holidays and leave",
  },
  {
    name: "Savings and gratuity",
    documents: "Employees' Provident Fund Act, Employees' Trust Fund Act, Payment of Gratuity Act",
  },
  {
    name: "Ending employment",
    documents: "Termination of Employment of Workmen Act, Minimum Retirement Age of Workers Act",
  },
  {
    name: "Maternity, women and young people",
    documents:
      "Maternity Benefits Ordinance, Employment of Women, Young Persons and Children Act",
  },
  {
    name: "Safety and injury",
    documents: "Factories Ordinance, Workmen's Compensation Ordinance",
  },
  {
    name: "Unions and disputes",
    documents: "Trade Unions Ordinance, Industrial Disputes Act, Employees' Councils Act",
  },
  {
    name: "Estates and work abroad",
    documents: "Estate labour laws, Sri Lanka Bureau of Foreign Employment Act",
  },
];

export default function About() {
  return (
    <Prose title="About Verity RAG">
      <div className="flex flex-col gap-4 text-lg">
        <p>
          Long official documents are hard to use. The wording is formal, the rules are spread over
          many files, and later amendments change earlier ones.
        </p>
        <p>
          Verity RAG answers questions from documents like these and shows you the lines each answer
          comes from, so you can check it yourself. When they don&apos;t hold an answer, it says so.
        </p>
        <p>
          It isn&apos;t tied to one subject. This site is a live demo of it on one set of documents:{" "}
          {DEMO}.
        </p>
      </div>

      <Section title="How an answer is made">
        <HowItWorks />
        <p>
          Open &quot;About this answer&quot; under any answer to see which models made it, how long
          it took and how each sentence did in the check.
        </p>
      </Section>

      <Section title={`The demo: ${DEMO}`} id="documents">
        <p>
          Labour law decides how much you are paid, how long you work and what you are owed when a
          job ends. In Sri Lanka it is spread over dozens of Acts, some from the 1930s and amended
          many times since.
        </p>
        <p>
          The demo has read {DOCUMENTS} documents, {PAGES} pages, in English. Most come from the Department of Labour,
          and the newest from the Department of Government Printing. The main ones are:
        </p>
        <dl className="flex flex-col">
          {TOPICS.map(({ name, documents }) => (
            <div key={name} className="grid gap-x-6 gap-y-1 border-t py-3 sm:grid-cols-[13rem_1fr]">
              <dt className="font-medium">{name}</dt>
              <dd className="text-muted-foreground">{documents}</dd>
            </div>
          ))}
        </dl>
        <p>
          The{" "}
          <TextLink href={`${REPO}/blob/main/corpus/sources.yaml`}>full list of documents</TextLink>{" "}
          gives the source of each one.
        </p>
      </Section>

      <Section title="Other documents">
        <p>
          To use Verity RAG for something else, such as company policies or manuals, you replace the
          documents, the instructions for the models, the test questions and the texts on this site.
          It suits documents with clear headings and numbered sections best. Only the labour law demo
          has been tested so far.
        </p>
        <p>
          The{" "}
          <TextLink href={`${REPO}#use-it-with-your-own-documents`}>steps are on GitHub</TextLink>.
        </p>
      </Section>

      <Section title="What it can't do" id="limits">
        <ul className="flex list-disc flex-col gap-2 pl-5">
          <li>It isn&apos;t a lawyer. For a decision that matters, ask one.</li>
          <li>
            It can be wrong. The usual mistakes are a condition left out, or no answer to a question
            it could have answered.
          </li>
          <li>It knows only the documents above, so a newer amendment may be missing.</li>
          <li>
            It writes about 30 answers a day for everyone together. After that it shows the matching
            passages without an answer.
          </li>
          <li>It sleeps when nobody uses it, so the first answer can take a minute or two.</li>
        </ul>
        <p>
          The project measures these on questions written for testing, and publishes the{" "}
          <TextLink href={`${REPO}#results`}>results</TextLink>, including the targets it misses.
        </p>
      </Section>

      <Section title="How it's built">
        <p>
          The web app runs on Next.js and Vercel, and the API on FastAPI and Google Cloud Run. The
          documents are stored in Postgres at Supabase, and Groq runs the open-weight language
          models. All of it fits in free plans.
        </p>
        <p>
          The code, the design and every test report are{" "}
          <TextLink href={REPO}>open on GitHub</TextLink>. If you get a wrong answer, please{" "}
          <TextLink href={`${REPO}/issues/new/choose`}>report it</TextLink>, without personal
          details.
        </p>
      </Section>
    </Prose>
  );
}
