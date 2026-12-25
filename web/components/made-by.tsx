import { Check, Clock, PenLine, ShieldCheck, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { withoutBold } from "@/lib/citations";
import { checkSummary, modelName, seconds } from "@/lib/format";
import type { Done, Verified } from "@/lib/types";

const CHECKS: Record<Verified, string> = {
  supported: "The cited passage supports this",
  partial: "The cited passage supports part of this",
  unsupported: "The cited passage doesn't support this",
  unchecked: "Not checked",
};

/** The models and the time behind a response, in one line. */
export function MadeBy({ result }: { result: Done }) {
  const { models, sentences } = result;
  const supported = sentences.every(({ verified }) => verified === "supported");
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
      {models?.generator && (
        <Item icon={<PenLine />}>
          Written by <strong>{modelName(models.generator)}</strong>
        </Item>
      )}
      {models?.verifier && (
        <Item icon={<ShieldCheck />}>
          Checked by <strong>{modelName(models.verifier)}</strong>
        </Item>
      )}
      {sentences.length > 0 && (
        <Item icon={supported ? <Check className="text-good" /> : <TriangleAlert className="text-destructive" />}>
          <span className={supported ? "text-good" : "text-destructive"}>
            {checkSummary(sentences)}
          </span>
        </Item>
      )}
      <Item icon={<Clock />}>{seconds(result.latency_ms)}</Item>
    </div>
  );
}

function Item({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 [&_strong]:font-medium [&_strong]:text-foreground [&_svg]:size-4">
      {icon}
      {children}
    </span>
  );
}

/** Every detail the API gives about a response. */
export function About({ result }: { result: Done }) {
  const { models, usage, sentences } = result;
  const used = (id: string | null) => (id ? modelName(id) : "Not used");
  const facts: [string, string][] = [
    ...(models
      ? ([
          ["Search model", used(models.embedding)],
          ["Ranking model", used(models.reranker)],
          ["Writing model", used(models.generator)],
          ["Checking model", used(models.verifier)],
        ] as [string, string][])
      : []),
    ["Total time", seconds(result.latency_ms)],
    ...(result.ttft_ms === null
      ? []
      : ([["First words after", seconds(result.ttft_ms)]] as [string, string][])),
    ...(usage
      ? ([
          [
            "Tokens",
            `${usage.input_tokens.toLocaleString("en")} read, ${usage.output_tokens.toLocaleString("en")} written`,
          ],
        ] as [string, string][])
      : []),
  ];
  return (
    <details className="rounded-3xl border bg-card p-5">
      <summary className="rounded font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring">
        About this answer
      </summary>
      <div className="mt-4 flex flex-col gap-6 text-sm">
        <dl className="grid gap-x-8 gap-y-2 sm:grid-cols-2">
          {facts.map(([name, value]) => (
            <div key={name} className="flex justify-between gap-4 border-b pb-2">
              <dt className="text-muted-foreground">{name}</dt>
              <dd className="text-right font-medium break-words">{value}</dd>
            </div>
          ))}
        </dl>
        {sentences.length > 0 && (
          <div>
            <h3 className="mb-2 font-medium">Automatic check of each cited sentence</h3>
            <ul className="flex flex-col gap-3">
              {sentences.map((sentence, index) => (
                <li key={index}>
                  {withoutBold(sentence.text)}
                  <span
                    className={`block ${sentence.verified === "supported" ? "text-good" : "text-destructive"}`}
                  >
                    {CHECKS[sentence.verified]} ({sentence.citations.join(", ")})
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-muted-foreground">
          Answer ID: <code className="break-all">{result.trace_id}</code>
        </p>
      </div>
    </details>
  );
}
