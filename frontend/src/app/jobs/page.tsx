import type { Metadata } from "next";
import { Suspense } from "react";
import { RingLoader } from "@/components/ring-mark";
import { JobsView } from "./jobs-view";

export const metadata: Metadata = {
  title: "AI job search agent: internships and fresher jobs in India",
  description:
    "Ask Sieve's AI agent for internships and entry-level jobs in plain words. It searches today's openings at 112 " +
    "companies, shows every step, and remembers your dealbreakers. Or browse every fresher-friendly role.",
  alternates: { canonical: "/jobs" },
  openGraph: { url: "/jobs" },
};

export default function JobsPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6">
      {/* the visible heading lives in the client-side chat; this one is in the server HTML */}
      <h1 className="sr-only">AI job search agent for internships and fresher jobs in India</h1>
      <Suspense fallback={<div className="py-20 text-center"><RingLoader label="Loading jobs" /></div>}>
        <JobsView />
      </Suspense>
    </div>
  );
}
