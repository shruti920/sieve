import type { Metadata, Viewport } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import { Intro, INTRO_SCRIPT } from "@/components/intro";
import { NavLinks } from "@/components/nav-links";
import { RingMark } from "@/components/ring-mark";
import { KEYWORDS, SITE_DESCRIPTION, SITE_NAME, SITE_TITLE, SITE_URL } from "@/lib/site";
import "./globals.css";

// the interface is set in Geist; the code font is kept for the agent's tool log
const jetbrains = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"] });
const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: SITE_TITLE, template: `%s · ${SITE_NAME}` },
  description: SITE_DESCRIPTION,
  applicationName: SITE_NAME,
  keywords: KEYWORDS,
  category: "jobs",
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    locale: "en_IN",
    url: "/",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
  },
  twitter: { card: "summary_large_image", title: SITE_TITLE, description: SITE_DESCRIPTION },
  robots: { index: true, follow: true, googleBot: { index: true, follow: true, "max-image-preview": "large", "max-snippet": -1 } },
  formatDetection: { telephone: false },
};

// Structured data (schema.org) so search engines know what the site is: the site itself and
// the free web app. Only facts that are true; no ratings or reviews.
const JSON_LD = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebSite",
      "@id": `${SITE_URL}/#website`,
      url: SITE_URL,
      name: SITE_NAME,
      description: SITE_DESCRIPTION,
      inLanguage: "en-IN",
    },
    {
      "@type": "WebApplication",
      "@id": `${SITE_URL}/#app`,
      name: SITE_NAME,
      url: `${SITE_URL}/jobs`,
      description: SITE_DESCRIPTION,
      applicationCategory: "BusinessApplication",
      operatingSystem: "Any (web browser)",
      isAccessibleForFree: true,
      offers: { "@type": "Offer", price: "0", priceCurrency: "INR" },
      audience: { "@type": "Audience", audienceType: "Students, interns and new graduates in India" },
    },
  ],
};

export const viewport: Viewport = { themeColor: "#09090b", colorScheme: "dark" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // the intro script may add a class to <html> before React loads
    <html lang="en-IN" suppressHydrationWarning className={`${jetbrains.variable} ${geistSans.variable} h-full antialiased`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: INTRO_SCRIPT }} />
        {/* a fixed constant with no "<" in it, so it can't close the script tag */}
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(JSON_LD) }} />
      </head>
      <body className="relative isolate flex min-h-full flex-col">
        <div aria-hidden className="top-gradient" />
        <Intro />
        {/* A floating bar inside the page container. Nearly opaque, so text scrolling under it
            never reads through and clashes with the menu (found on phones). */}
        <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
          <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-2 rounded-2xl border border-line bg-bg/90 pl-3 pr-2 backdrop-blur-xl sm:pl-4">
            <Link href="/" className="flex shrink-0 items-center gap-2 rounded-md py-2 text-[1.0625rem] font-semibold tracking-tight" aria-label="Sieve home">
              <RingMark size={24} />
              <span className="hidden min-[380px]:inline">Sieve</span>
            </Link>
            <NavLinks />
          </div>
        </header>
        <main className="flex-1">{children}</main>
        <footer className="border-t border-line">
          <div className="mx-auto mt-16 flex max-w-6xl flex-col gap-2 px-4 py-8 text-small text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <span className="flex items-center gap-2 font-semibold text-ink">
              <RingMark size={18} /> Sieve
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
