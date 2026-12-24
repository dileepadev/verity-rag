import type { Metadata } from "next";
import { Geist, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";

import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist" });
const serif = Source_Serif_4({ subsets: ["latin"], variable: "--font-source-serif" });

export const metadata: Metadata = {
  title: "Verity RAG: Sri Lanka's labour law, with citations",
  description: "Questions about Sri Lanka's labour law, answered with page citations.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body className="flex min-h-dvh flex-col font-sans antialiased">
        <header className="border-b">
          <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-4 px-4 py-3">
            <Link href="/" className="font-serif text-lg font-semibold">
              Verity RAG
            </Link>
            <nav className="flex gap-4 text-sm">
              <Link href="/privacy" className="underline-offset-4 hover:underline">
                Privacy
              </Link>
              <a
                href="https://github.com/dileepadev/verity-rag"
                className="underline-offset-4 hover:underline"
              >
                Source code
              </a>
            </nav>
          </div>
        </header>
        <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-4 py-10">
          {children}
        </main>
        <footer className="border-t">
          <p className="mx-auto w-full max-w-3xl px-4 py-4 text-sm text-muted-foreground">
            AI-generated answers based only on the listed documents. Not legal advice.
          </p>
        </footer>
      </body>
    </html>
  );
}
