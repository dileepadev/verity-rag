import { CopyButton } from "@/components/copy-button";
import { Stage } from "@/components/stage";
import { EMAIL, REPO } from "@/lib/site";

/** How to reach the maintainer; on every page, above the footer links. */
export function Contact() {
  return (
    <section id="contact">
      <Stage className="flex flex-col gap-10 px-6 py-16 sm:px-14 sm:py-24">
        <div className="flex max-w-xl flex-col gap-5">
          <h2 className="display text-4xl sm:text-6xl">Questions about the project?</h2>
          <p className="text-lg text-white/90">
            Write to the maintainer. Feedback and ideas are welcome too, but not legal questions
            about your own case. If an answer is wrong, you can also{" "}
            <a
              href={`${REPO}/issues/new/choose`}
              className="rounded font-medium underline underline-offset-4 outline-none hover:decoration-2 focus-visible:ring-3 focus-visible:ring-white"
            >
              report it on GitHub
            </a>
            .
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <a
            href={`mailto:${EMAIL}`}
            className="rounded-full bg-white px-6 py-3 text-lg font-semibold text-[#0b1150] transition-transform outline-none hover:scale-[1.03] focus-visible:ring-3 focus-visible:ring-white/60 sm:text-2xl"
          >
            {EMAIL}
          </a>
          <CopyButton text={EMAIL} label="Copy" />
        </div>
      </Stage>
    </section>
  );
}
