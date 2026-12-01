import { Suspense } from "react";
import { RingLoader } from "@/components/ring-mark";
import { JobsView } from "./jobs-view";

export const metadata = { title: "Jobs · Sieve" };

export default function JobsPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <Suspense fallback={<div className="py-20 text-center"><RingLoader label="Loading jobs" /></div>}>
        <JobsView />
      </Suspense>
    </div>
  );
}
