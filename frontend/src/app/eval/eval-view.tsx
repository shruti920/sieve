"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Spinner } from "@/components/ui";
import { api, type ApiError, type Report } from "@/lib/api";

const BASELINE = "vector/query+filter";

export function EvalView() {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [persona, setPersona] = useState<string | null>(null);

  useEffect(() => {
    api.evalReports().then((r) => setReports(r.reports)).catch((e: ApiError) => setError(e.message));
  }, []);

  if (error) return <div className="mt-8"><ErrorNote>{error}</ErrorNote></div>;
  if (!reports) return <div className="mt-8"><Spinner label="Loading the eval reports" /></div>;

  const summary = reports.find((r) => r.id === "summary");
  const agent = reports.find((r) => r.id === "agent");
  const personas = reports.filter((r) => r.id !== "summary" && r.id !== "agent");
  const shown = personas.find((p) => p.id === (persona ?? personas[0]?.id));
  const row = (name: string) => summary?.rows.find((r) => r.system === name);
  const rerank = summary?.rows.find((r) => r.system.startsWith("rerank"));
  const base = row(BASELINE);
  const plain = row("vector/query");
  const agentLine = agent?.text.find((t) => t.includes("checks passed")) ?? "";
  const agentScore = agentLine.match(/\*\*(\d+) \/ (\d+) checks passed\*\*/);
  const invented = agentLine.match(/Invented job ids: (\d+)/);

  return (
    <div className="mt-8 space-y-12">
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Ranking quality, search only" value={plain?.["nDCG@10"]} note="nDCG@10, typed query, no filter" />
        <Stat label="+ level dealbreaker filter" value={base?.["nDCG@10"]} note="only jobs at the person's level" />
        <Stat label="+ AI rerank" value={rerank?.["nDCG@10"]} note="an LLM judges the top 20 against the resume" strong />
        <Stat label="Agent checks passed"
          value={agentScore ? `${agentScore[1]}/${agentScore[2]}` : undefined}
          note={invented ? `${invented[1]} invented jobs` : "scripted conversations"} />
      </section>

      {summary && (
        <section>
          <h2 className="text-h2 font-semibold tracking-tight">Every system, averaged over {personaCount(summary)} test personas</h2>
          <p className="mt-3 max-w-3xl text-sm text-muted">
            <strong className="text-ink">nDCG@10</strong> (0 to 1) rewards putting the best jobs first.{" "}
            <strong className="text-ink">P@5</strong> is the share of the top 5 worth showing.{" "}
            <strong className="text-ink">R@10</strong> is the share of all good jobs that made the top 10.
            Keyword = word matching, vector = meaning (embeddings), hybrid = both merged.
          </p>
          <Notes report={summary} />
          <MetricTable report={summary} highlight={rerank?.system} />
        </section>
      )}

      {agent && (
        <section>
          <h2 className="text-h2 font-semibold tracking-tight">The agent eval</h2>
          <p className="mt-3 max-w-3xl text-sm text-muted">
            Each turn of a scripted conversation is checked by code: did it call the right tools, save the preference
            with the user&rsquo;s own words, keep every dealbreaker, and cite only real jobs?
          </p>
          <AgentTable report={agent} />
        </section>
      )}

      {personas.length > 0 && (
        <section>
          <h2 className="text-h2 font-semibold tracking-tight">Per persona</h2>
          <div className="mt-3 flex flex-wrap gap-2" role="tablist">
            {personas.map((p) => (
              <button key={p.id} role="tab" aria-selected={shown?.id === p.id} onClick={() => setPersona(p.id)}
                className={`rounded-md border px-3 py-1.5 text-sm ${shown?.id === p.id ? "border-line-strong bg-surface-2 text-ink" : "border-line text-muted hover:text-ink"}`}>
                {p.id}
              </button>
            ))}
          </div>
          {shown && (
            <div className="mt-4">
              {shown.text.map((t, i) => <p key={i} className="text-sm text-muted">{t.replace(/\*\*/g, "")}</p>)}
              <Notes report={shown} />
              <MetricTable report={shown} highlight={shown.rows.find((r) => r.system.startsWith("rerank"))?.system} />
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function personaCount(r: Report): number {
  return r.text.filter((t) => t.startsWith("- `")).length || 5;
}

function Stat({ label, value, note, strong }: { label: string; value?: string; note: string; strong?: boolean }) {
  return (
    <div className={`rounded-xl border border-line bg-surface p-5 ${strong ? "" : ""}`}>
      <p className="text-sm text-muted">{label}</p>
      <p className={`mt-2 font-mono text-h2 tabular-nums ${strong ? "text-accent" : ""}`}>{value ?? "–"}</p>
      <p className="mt-1 text-xs text-muted">{note}</p>
    </div>
  );
}

function Notes({ report }: { report: Report }) {
  if (!report.notes.length) return null;
  return (
    <ul className="mt-3 space-y-1">
      {report.notes.map((n) => (
        <li key={n} className="rounded-md bg-unclear-soft px-3 py-1.5 text-xs text-unclear">{n}</li>
      ))}
    </ul>
  );
}

function MetricTable({ report, highlight }: { report: Report; highlight?: string }) {
  const metric = "nDCG@10";
  const best = Math.max(...report.rows.map((r) => Number(r[metric]) || 0));
  return (
    <div className="border border-line bg-surface mt-4 overflow-x-auto rounded-xl">
      <table className="w-full min-w-[560px] text-sm">
        <thead>
          <tr className="border-b border-line text-left text-muted">
            {report.columns.map((c) => <th key={c} scope="col" className="px-3 py-2 font-medium">{c === "system" ? "System" : c}</th>)}
          </tr>
        </thead>
        <tbody>
          {report.rows.map((r) => {
            const hl = r.system === highlight;
            return (
              <tr key={r.system} className={`border-b border-line last:border-0 ${hl ? "bg-accent-soft" : ""}`}>
                {report.columns.map((c) =>
                  c === "system" ? (
                    <th key={c} scope="row" className={`px-3 py-2 text-left font-mono text-xs ${hl ? "font-semibold text-accent" : "font-normal"}`}>{r[c]}</th>
                  ) : c === metric ? (
                    <td key={c} className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span className="w-9 tabular-nums">{r[c]}</span>
                        <span className="h-1.5 flex-1 rounded-full bg-surface-2">
                          <span className={`block h-1.5 rounded-full ${Number(r[c]) === best ? "bg-accent" : "bg-line-strong"}`}
                            style={{ width: `${(Number(r[c]) || 0) * 100}%` }} />
                        </span>
                      </div>
                    </td>
                  ) : (
                    <td key={c} className="px-3 py-2 tabular-nums">{r[c]}</td>
                  ),
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function AgentTable({ report }: { report: Report }) {
  return (
    <div className="border border-line bg-surface mt-4 overflow-x-auto rounded-xl">
      <table className="w-full min-w-[560px] text-sm">
        <thead>
          <tr className="border-b border-line text-left text-muted">
            <th scope="col" className="px-3 py-2 font-medium">Scenario</th>
            <th scope="col" className="px-3 py-2 font-medium">Turn</th>
            <th scope="col" className="px-3 py-2 font-medium">Check</th>
            <th scope="col" className="px-3 py-2 font-medium">Result</th>
          </tr>
        </thead>
        <tbody>
          {report.rows.map((r, i) => (
            <tr key={i} className="border-b border-line last:border-0" title={r.detail}>
              <td className="px-3 py-1.5 font-mono text-xs">{r.scenario}</td>
              <td className="px-3 py-1.5 tabular-nums">{r.turn}</td>
              <td className="px-3 py-1.5">{r.check}</td>
              <td className="px-3 py-1.5">{r.result === "✅" ? <span className="text-fit">Pass</span> : <span className="text-aside">Fail</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
