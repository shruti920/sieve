import type { Metadata, Viewport } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import { Intro, INTRO_SCRIPT } from "@/components/intro";
import { NavLinks } from "@/components/nav-links";
import { RingMark } from "@/components/ring-mark";
import "./globals.css";

// the interface is set in a code font; a plain sans is kept for long posting text
const jetbrains = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"] });
const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Sieve: jobs for interns and freshers, with reasons",
  description:
    "Sieve reads thousands of real job postings every day and shows interns and new graduates in India the ones that fit, with the evidence for every yes and every no.",
};

export const viewport: Viewport = { themeColor: "#000000", colorScheme: "dark" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // the intro script may add a class to <html> before React loads
    <html lang="en" suppressHydrationWarning className={`${jetbrains.variable} ${geistSans.variable} h-full antialiased`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: INTRO_SCRIPT }} />
      </head>
      <body className="relative isolate flex min-h-full flex-col">
        <div aria-hidden className="top-gradient" />
        <Intro />
        {/* A floating bar inside the page container. 92% black, so text scrolling under it never
            reads through and clashes with the menu (found on phones). */}
        <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
          <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-2 rounded-xl border border-line bg-black/[0.92] pl-3 pr-2 backdrop-blur-md sm:pl-4">
            <Link href="/" className="flex shrink-0 items-center gap-2 rounded-md py-2 text-body font-semibold" aria-label="Sieve home">
              <RingMark size={22} />
              <span className="hidden min-[380px]:inline">sieve</span>
            </Link>
            <NavLinks />
          </div>
        </header>
        <main className="flex-1">{children}</main>
        <footer className="border-t border-line">
          <div className="mx-auto mt-16 flex max-w-6xl flex-col gap-2 px-4 py-8 text-small text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <span className="flex items-center gap-2 text-ink">
              <RingMark size={16} /> sieve
            </span>
            <span className="max-w-[60ch]">
              Jobs come from public company job boards (Greenhouse, Lever, Ashby, SmartRecruiters), refreshed daily.
              Always check the posting before applying.
            </span>
          </div>
        </footer>
      </body>
    </html>
  );
}
