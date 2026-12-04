import type { Metadata } from "next";
import { EvalView } from "./eval-view";

export const metadata: Metadata = {
  title: "How good is Sieve? Evaluation results",
  description:
    "How Sieve's job matching is measured: ranking quality (nDCG@10, P@5) on hand-graded test personas, the AI " +
    "rerank, and scripted checks of the AI agent. The latest numbers, straight from the eval reports.",
  alternates: { canonical: "/eval" },
  openGraph: { url: "/eval" },
};

export default function EvalPage() {
  return (
    <div className="relative mx-auto max-w-5xl px-4 py-10">
      <h1 className="text-[2rem] font-semibold leading-[1.1] tracking-tight sm:text-[2.75rem]">How good is Sieve?</h1>
      <p className="mt-4 max-w-3xl text-muted">
        Every ranking idea in Sieve was scored against hand-graded jobs for test personas (made-up people with
        different backgrounds) before it was kept. The agent has its own test: scripted conversations where code checks
        every answer. These are the latest numbers, straight from the eval reports.
      </p>
      <EvalView />
    </div>
  );
}
