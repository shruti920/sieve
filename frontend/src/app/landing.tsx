"use client";

// The landing page's live parts. The page (page.tsx) is server-rendered and readable
// without these; they add live numbers and the scroll reveal.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { RingMark } from "@/components/ring-mark";
import { api, type Report, type Stats } from "@/lib/api";

const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Fades sections in as they scroll into view (any element with the "reveal" class). */
export function RevealOnScroll() {
  useEffect(() => {
    const els = document.querySelectorAll(".reveal");
    if (reducedMotion()) { els.forEach((el) => el.classList.add("shown")); return; }
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) { e.target.classList.add("shown"); io.unobserve(e.target); }
    }, { threshold: 0.15 });
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);
  return null;
}

let statsPromise: Promise<Stats> | null = null;
function useStats(): Stats | null {
  const [s, setS] = useState<Stats | null>(null);
  useEffect(() => {
    statsPromise ??= api.stats();
    statsPromise.then(setS).catch(() => { statsPromise = null; });
  }, []);
  return s;
}

let evalPromise: Promise<{ reports: Report[] }> | null = null;
function useEvalReports(): Report[] | null {
  const [r, setR] = useState<Report[] | null>(null);
  useEffect(() => {
    evalPromise ??= api.evalReports();
    evalPromise.then((x) => setR(x.reports)).catch(() => { evalPromise = null; });
  }, []);
  return r;
}

const fmt = (n: number) => n.toLocaleString("en-IN");

/** Three live facts under the hero text, in a quiet row. */
export function HeroNumbers() {
  const s = useStats();
  const items: [string, string][] = [
    [s ? fmt(s.open_jobs) : "…", "open roles read"],
    [s ? `${s.decided_pct}%` : "…", "decided with a reason"],
    [s ? fmt(s.in_pool) : "…", "fit freshers today"],
  ];
  return (
    <dl className="grid max-w-md grid-cols-3 gap-6 border-t border-line pt-6">
      {items.map(([v, label]) => (
        <div key={label}>
          <dd className="text-h3 tabular-nums text-ink">{v}</dd>
          <dt className="mt-1 text-caption text-muted">{label}</dt>
        </div>
      ))}
    </dl>
  );
}

/** A grid of the companies whose boards Sieve reads (most open roles first), with hatched
 *  cells in between, like a wall of logos without needing anyone's logo. */
export function CompanyGrid() {
  const s = useStats();
  const names = s?.company_names?.slice(0, 12) ?? [];
  const cells = names.length ? names : Array.from({ length: 12 }, () => "");
  return (
    <div>
      <p className="text-small text-muted">Reading the job boards of {s ? s.companies : 112} companies, including</p>
      <ul className="mt-4 grid grid-cols-2 border-l border-t border-line sm:grid-cols-4 lg:grid-cols-6">
        {cells.map((n, i) => (
          <li key={i} className={`flex h-16 items-center justify-center border-b border-r border-line px-2 text-center text-small sm:h-20 ${
            (Math.floor(i / 2) + i) % 2 ? "hatch text-faint" : "text-ink"}`}>
            {n || "…"}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- the demo session

const DEMO_USER = "No sales roles, ever. Find me backend internships in Bengaluru.";
const DEMO_TOOLS: [string, string][] = [
  ['remember(exclude_word="sales")', 'saved · you said "No sales roles, ever."'],
  ['remember(city="Bengaluru")', "saved"],
  ['search_jobs("backend internships")', "8 jobs · 2 dealbreakers applied"],
];
const DEMO_ANSWER = "Two strong matches, no sales roles. Both are internships in Bengaluru:";
const DEMO_JOBS: [string, string, string][] = [
  ["Backend Engineering Intern", "FamPay", "Internship · Bengaluru"],
  ["Software Development Engineer Intern", "HackerRank", "Internship · 6 months · Bengaluru"],
];
// timeline in ms: type the question, run the tools one by one, stream the answer, show the jobs
const T_USER = 1300, T_TOOL0 = 1600, T_TOOL_GAP = 500, T_ANSWER = 3300, T_ANSWER_LEN = 1100, T_JOBS = 4500, T_END = 5200;

/** A scripted example of the agent at work, played once when it scrolls into view. */
export function DemoChat() {
  const box = useRef<HTMLDivElement>(null);
  // "reduce motion": start at the end, fully shown
  const [t, setT] = useState(() => (reducedMotion() ? T_END : 0));
  const [run, setRun] = useState(0);

  useEffect(() => {
    const el = box.current;
    if (!el || reducedMotion()) return;
    let raf = 0;
    let start = 0;
    const tick = (now: number) => {
      start ||= now;
      const e = now - start;
      setT(e);
      if (e < T_END) raf = requestAnimationFrame(tick);
    };
    const io = new IntersectionObserver(([en]) => {
      if (en.isIntersecting) { io.disconnect(); raf = requestAnimationFrame(tick); }
    }, { threshold: 0.4 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [run]);

  const typed = DEMO_USER.slice(0, Math.round(Math.min(1, t / T_USER) * DEMO_USER.length));
  const answer = DEMO_ANSWER.slice(0, Math.round(Math.min(1, Math.max(0, t - T_ANSWER) / T_ANSWER_LEN) * DEMO_ANSWER.length));
  const busy = t > T_USER && t < T_ANSWER;

  return (
    <div ref={box} className="overflow-hidden rounded-xl border border-line bg-surface">
      <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
        <span className="flex items-center gap-2 text-small">
          <RingMark size={18} spinning={busy} /> sieve-agent
        </span>
        <span className="flex items-center gap-2 text-caption text-muted">
          <span className={`h-1.5 w-1.5 rounded-full ${busy ? "bg-unclear" : "bg-fit"}`} />
          {busy ? "working" : "ready"}
        </span>
      </div>
      <div className="min-h-[22rem] space-y-4 p-4 text-small sm:p-5">
        <p className={`flex gap-2 ${t < T_USER ? "caret" : ""}`}>
          <span className="text-accent">›</span><span>{typed}</span>
        </p>
        {t > T_TOOL0 && (
          <ul className="space-y-1.5 border-l border-line-strong pl-3 text-caption text-muted">
            {DEMO_TOOLS.map(([call, result], i) => {
              const at = T_TOOL0 + i * T_TOOL_GAP;
              if (t < at) return null;
              const done = t > at + T_TOOL_GAP * 0.7;
              return (
                <li key={call} className="break-words">
                  <span className="text-ink">→ {call}</span>{" "}
                  {done ? <span className="text-fit">✓ {result}</span> : <span>…</span>}
                </li>
              );
            })}
          </ul>
        )}
        {t > T_ANSWER && <p className={t < T_ANSWER + T_ANSWER_LEN ? "caret" : ""}>{answer}</p>}
        {t > T_JOBS && (
          <ul className="grid gap-2 sm:grid-cols-2">
            {DEMO_JOBS.map(([title, company, meta], i) => (
              <li key={title} className="rise rounded-lg border border-line bg-black p-3" style={{ animationDelay: `${i * 120}ms` }}>
                <p className="font-semibold text-ink">{title}</p>
                <p className="mt-1 text-caption text-muted">{company} · {meta}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-caption text-faint">
        <span>Example session with real jobs from today; the live agent may answer differently.</span>
        {t >= T_END && (
          <button onClick={() => { setT(0); setRun((r) => r + 1); }} className="shrink-0 rounded-md px-2 py-1 text-muted hover:text-ink">
            replay
          </button>
        )}
      </div>
    </div>
  );
}


/** How many jobs survive each stage. Log-scale bars, so 10 is still visible next to 12,648. */
export function Funnel() {
  const s = useStats();
  const read = s?.open_jobs ?? 12648;
  const rows: [string, number, string][] = [
    ["Open roles read today", read, "from 112 company job boards"],
    ["Left after the rules", s ? s.in_pool + s.unclear : 262, "senior, other countries and placeholders set aside"],
    ["Fit interns and freshers", s?.in_pool ?? 150, "after an AI read the unclear ones"],
    ["Ranked for you", 10, "by meaning, with your dealbreakers applied"],
  ];
  const max = Math.log10(read);
  return (
    <ol className="space-y-6">
      {rows.map(([label, n, note], i) => (
        <li key={label} className="reveal" style={{ transitionDelay: `${i * 100}ms` }}>
          <div className="flex items-baseline justify-between gap-4">
            <span className="text-body text-ink">{label}</span>
            <span className="text-body tabular-nums text-ink">{i === 3 ? "top 10" : fmt(n)}</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2">
            <div className={`grow-bar h-full rounded-full ${i === 3 ? "bg-accent" : "bg-line-strong"}`}
              style={{ width: `${Math.max(2, (Math.log10(n) / max) * 100)}%` }} />
          </div>
          <p className="mt-2 text-small text-muted">{note}</p>
        </li>
      ))}
    </ol>
  );
}

/** The evidence, in one small panel: ranking quality as stages were added, and the agent eval. */
export function EvalPanel() {
  const reports = useEvalReports();
  const summary = reports?.find((r) => r.id === "summary");
  const agent = reports?.find((r) => r.id === "agent");
  const ndcg = (pred: (s: string) => boolean) => {
    const v = Number(summary?.rows.find((x) => pred(x.system))?.["nDCG@10"]);
    return Number.isNaN(v) ? null : v;
  };
  const steps: [string, number | null][] = [
    ["Search only", ndcg((s) => s === "vector/query")],
    ["+ level filter", ndcg((s) => s === "vector/query+filter")],
    ["+ AI rerank", ndcg((s) => s.startsWith("rerank"))],
  ];
  const agentScore = agent?.text.join(" ").match(/\*\*(\d+) \/ (\d+) checks passed\*\*/);
  return (
    <div className="rounded-xl border border-line bg-surface p-6">
      <h3 className="text-h3 font-semibold tracking-tight">Measured, not claimed</h3>
      <p className="mt-2 text-small text-muted">
        Ranking quality (nDCG@10, 0 to 1) on hand-graded test personas, as each stage was added.
      </p>
      <dl className="mt-6 space-y-3">
        {steps.map(([label, v], i) => (
          <div key={label} className="flex items-baseline justify-between gap-4 border-b border-line pb-3 last:border-0">
            <dt className="text-small text-muted">{label}</dt>
            <dd className={`text-body tabular-nums ${i === 2 ? "text-accent" : "text-ink"}`}>
              {v == null ? "…" : v.toFixed(2)}
            </dd>
          </div>
        ))}
        <div className="flex items-baseline justify-between gap-4 pt-1">
          <dt className="text-small text-muted">Agent checks passed</dt>
          <dd className="text-body tabular-nums text-ink">{agentScore ? `${agentScore[1]}/${agentScore[2]}` : "…"}</dd>
        </div>
      </dl>
      <Link href="/eval" className="mt-6 inline-block text-small text-ink underline underline-offset-4 hover:text-accent">
        See the full evaluation
      </Link>
    </div>
  );
}
