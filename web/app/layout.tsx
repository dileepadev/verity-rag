import type { Metadata, Viewport } from "next";
import { Funnel_Display, Funnel_Sans, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";

import { Contact } from "@/components/contact";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { DEMO, REPO } from "@/lib/site";

import "./globals.css";

const sans = Funnel_Sans({ subsets: ["latin"], variable: "--font-funnel-sans" });
const display = Funnel_Display({ subsets: ["latin"], variable: "--font-funnel-display" });
const serif = Source_Serif_4({ subsets: ["latin"], variable: "--font-source-serif" });

export const metadata: Metadata = {
  title: "Verity RAG: answers you can check",
  description: `Answers from long documents, with the page each one comes from. The live demo covers ${DEMO}.`,
};

// The saved choice, or else the system's. It runs before the first paint, so the page doesn't
// flash in the wrong theme.
const THEME = `try { var theme = localStorage.getItem("theme") } catch {}
if (theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches)
  document.documentElement.classList.add("dark")`;

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f9fafd" },
    { media: "(prefers-color-scheme: dark)", color: "#04060f" },
  ],
};

const LINK =
  "rounded text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring";

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      data-scroll-behavior="smooth"
      suppressHydrationWarning // the script below adds "dark"
      className={`${sans.variable} ${display.variable} ${serif.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME }} />
      </head>
      <body className="flex min-h-dvh flex-col font-sans antialiased">
        <header className="sticky top-3 z-40 mt-6 px-6 sm:mt-9 sm:px-8">
          <div className="mx-auto flex h-14 w-full max-w-4xl items-center justify-between gap-3 rounded-full border bg-background/92 pr-2 pl-3 shadow-lg shadow-black/10 backdrop-blur-xl">
            <Link
              href="/"
              className="flex items-center gap-2.5 rounded-full font-heading font-semibold tracking-tight whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring"
            >
              <Logo className="size-7" />
              Verity RAG
            </Link>
            <nav aria-label="Main" className="flex items-center gap-3.5 text-sm sm:gap-7">
              <Link href="/about" className={LINK}>
                About
              </Link>
              <a href="#contact" className={LINK}>
                Contact
              </a>
              <a href={REPO} className={`${LINK} max-[25rem]:hidden`}>
                GitHub
              </a>
              <ThemeToggle />
            </nav>
          </div>
        </header>
        <main className="flex flex-1 flex-col">{children}</main>
        <footer className="px-3 sm:px-5">
          <Contact />
          <div className="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-x-10 gap-y-4 px-4 py-10 text-sm text-muted-foreground sm:px-6">
            <p className="max-w-prose">
              AI-generated answers based only on the listed documents. Not legal advice.
            </p>
            <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2">
              <Link href="/about" className={LINK}>
                About
              </Link>
              <Link href="/privacy" className={LINK}>
                Privacy
              </Link>
              <a href={REPO} className={LINK}>
                GitHub
              </a>
              <a href={`${REPO}/blob/main/LICENSE`} className={LINK}>
                MIT License
              </a>
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
