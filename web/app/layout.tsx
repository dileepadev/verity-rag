import type { Metadata } from "next";
import { Geist, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";

import { Logo } from "@/components/logo";
import { REPO } from "@/lib/site";

import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist" });
const serif = Source_Serif_4({ subsets: ["latin"], variable: "--font-source-serif" });

export const metadata: Metadata = {
  title: "Verity RAG: Sri Lanka's labour law, with citations",
  description: "Questions about Sri Lanka's labour law, answered with page citations.",
};

const FOCUS = "rounded outline-none focus-visible:ring-3 focus-visible:ring-ring";

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body className="flex min-h-dvh flex-col font-sans antialiased">
        <header className="bg-band text-band-foreground">
          <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4">
            <Link href="/" className={`flex items-center gap-2.5 text-lg font-semibold ${FOCUS}`}>
              <Logo className="size-7" />
              Verity RAG
            </Link>
            <nav aria-label="Main" className="flex gap-5 text-sm">
              <Link href="/about" className={`underline-offset-4 hover:underline ${FOCUS}`}>
                About
              </Link>
              <Link href="/privacy" className={`underline-offset-4 hover:underline ${FOCUS}`}>
                Privacy
              </Link>
              <a href={REPO} className={`underline-offset-4 hover:underline ${FOCUS}`}>
                Source code
              </a>
            </nav>
          </div>
        </header>
        <main className="flex flex-1 flex-col">{children}</main>
        <footer className="border-t">
          <div className="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-x-10 gap-y-3 px-4 py-6 text-sm text-muted-foreground">
            <p className="max-w-prose">
              AI-generated answers based only on the listed documents. Not legal advice.
            </p>
            <p>
              Open source under the{" "}
              <a
                href={`${REPO}/blob/main/LICENSE`}
                className={`underline underline-offset-4 hover:text-foreground ${FOCUS}`}
              >
                MIT License
              </a>
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
