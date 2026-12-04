"use client";

// The landing page's live parts. The page (page.tsx) is server-rendered and readable
// without these; they add the prompt box, live numbers, logos and the scroll reveal.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { CompanyLogo } from "@/components/company-logo";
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

/** A small pill above the headline: the data is live, and how fresh it is. */
export function LiveBadge() {
  const s = useStats();
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface/80 py-1.5 pl-3 pr-4 text-small text-muted backdrop-blur">
      <span className="relative flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-fit opacity-60" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-fit" />
      </span>
      {s ? (
        <span><span className="text-ink tabular-nums">{fmt(s.open_jobs)}</span> open roles read today · <span className="text-ink tabular-nums">{fmt(s.in_pool)}</span> fit freshers</span>
      ) : (
        <span>Reading today&apos;s job boards…</span>
      )}
    </span>
  );
}

const HERO_CHIPS = [
  { label: "Backend internships, no sales", prompt: "I never want sales roles. Find me backend internships." },
  { label: "Open to the 2027 batch", prompt: "Which internships accept 2027 graduates?" },
  { label: "AI / ML roles in Bengaluru", prompt: "Find me AI or machine learning roles in Bengaluru open to freshers." },
];

/** A real prompt box: what you type is asked on the agent page (/jobs?q=...). */
export function HeroPrompt({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const ask = (q: string) => { if (q.trim()) router.push(`/jobs?q=${encodeURIComponent(q.trim())}`); };
  return (
    <div>
      <form onSubmit={(e) => { e.preventDefault(); ask(text); }}
        className="prompt-glow flex items-center gap-2 rounded-2xl border border-line-strong bg-surface p-2.5 pl-5 text-left shadow-[0_24px_80px_-32px_rgb(0_0_0/0.8)]">
        <label htmlFor={compact ? "ask-2" : "ask"} className="sr-only">Ask Sieve for a job</label>
        <input id={compact ? "ask-2" : "ask"} value={text} onChange={(e) => setText(e.target.value)}
          placeholder="Frontend internship in Bengaluru, no sales, I like fintech"
          className="h-12 min-w-0 flex-1 bg-transparent text-body text-ink placeholder:text-faint focus:outline-none sm:text-lead" />
        <button type="submit" aria-label="Ask the agent"
          className="inline-flex h-12 shrink-0 items-center gap-2 rounded-xl bg-accent px-4 text-small font-semibold text-accent-ink transition-colors hover:bg-accent-hover sm:px-5">
          <span className="hidden sm:inline">Ask Sieve</span>
          <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M4 10h12M11 5l5 5-5 5" />
          </svg>
        </button>
      </form>
      {!compact && (
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          {HERO_CHIPS.map((c) => (
            <button key={c.label} onClick={() => ask(c.prompt)}
              className="rounded-full border border-line bg-surface/60 px-3.5 py-1.5 text-small text-muted transition-colors hover:border-line-strong hover:text-ink">
              {c.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** The companies whose boards Sieve reads (most open roles first), as a slow endless strip. */
export function LogoMarquee() {
  const s = useStats();
  const logos = s?.company_logos ?? [];
  return (
    <div>
      <p className="text-center text-small text-faint">
        Reading the live job boards of {s ? s.companies : 112} companies, including
      </p>
      <div className="fade-x mt-6 overflow-hidden">
        {logos.length ? (
          // two copies back to back, moved by half its width, loop without a seam
          <ul className="marquee gap-3 pr-3">
            {[...logos, ...logos].map((l, i) => (
              <li key={i} aria-hidden={i >= logos.length}
                className="flex shrink-0 items-center gap-3 rounded-2xl border border-line bg-surface/70 py-2.5 pl-2.5 pr-5">
                <CompanyLogo name={l.name} domain={l.domain} size={32} />
                <span className="whitespace-nowrap text-small font-medium text-ink/90">{l.name}</span>
              </li>
            ))}
          </ul>
        ) : (
          <div className="h-[54px]" />
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- the demo session

const DEMO_USER = "No sales roles, ever. Find me backend internships in Bengaluru.";
const DEMO_TOOLS: [string, string][] = [
  ['remember(exclude_word="sales")', 'saved · "No sales roles, ever."'],
  ['remember(city="Bengaluru")', "saved"],
  ['search_jobs("backend internships")', "8 jobs · 2 dealbreakers applied"],
];
const DEMO_ANSWER = "Two strong matches, and no sales roles. Both are internships in Bengaluru:";
const DEMO_JOBS: { title: string; company: string; domain: string; meta: string }[] = [
  { title: "Backend Engineering Intern", company: "FamPay", domain: "fampay.in", meta: "Internship · Bengaluru" },
  { title: "Software Development Engineer Intern", company: "HackerRank", domain: "hackerrank.com", meta: "6 months · Bengaluru" },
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
    <div ref={box} className="relative">
      {/* a soft orange light behind the window */}
      <div aria-hidden className="absolute -inset-10 -z-10 rounded-[3rem] bg-[radial-gradient(closest-side,rgb(255_107_44/0.16),transparent)]" />
      <div className="overflow-hidden rounded-2xl border border-line-strong bg-surface shadow-[0_40px_120px_-40px_rgb(0_0_0/0.9)]">
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <span className="flex items-center gap-1.5" aria-hidden>
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
          </span>
          <span className="flex items-center gap-2 text-caption text-muted">
            <span className={`h-1.5 w-1.5 rounded-full ${busy ? "bg-unclear" : "bg-fit"}`} />
            {busy ? "Sieve is working" : "Sieve agent"}
          </span>
        </div>
        <div className="min-h-[25rem] space-y-5 p-5 sm:p-6">
          <div className="flex justify-end">
            <p className={`max-w-[85%] rounded-2xl rounded-br-md bg-surface-2 px-4 py-2.5 text-small text-ink ${t < T_USER ? "caret" : ""}`}>
              {typed || " "}
            </p>
          </div>
          {t > T_TOOL0 && (
            <div className="flex items-start gap-3">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-line bg-bg">
                <RingMark size={18} spinning={busy} />
              </span>
              <div className="min-w-0 flex-1 space-y-4 pt-0.5">
                <ul className="space-y-1 rounded-xl border border-line bg-bg/60 px-3.5 py-2.5 font-mono text-caption text-muted">
                  {DEMO_TOOLS.map(([call, result], i) => {
                    const at = T_TOOL0 + i * T_TOOL_GAP;
                    if (t < at) return null;
                    const done = t > at + T_TOOL_GAP * 0.7;
                    return (
                      <li key={call} className="flex gap-2 break-words">
                        <span className={done ? "text-fit" : "text-faint"}>{done ? "✓" : "·"}</span>
                        <span className="min-w-0"><span className="text-ink">{call}</span>{done && <span className="text-faint"> {result}</span>}</span>
                      </li>
                    );
                  })}
                </ul>
                {t > T_ANSWER && <p className={`text-small text-ink ${t < T_ANSWER + T_ANSWER_LEN ? "caret" : ""}`}>{answer}</p>}
                {t > T_JOBS && (
                  <ul className="grid gap-3 sm:grid-cols-2">
                    {DEMO_JOBS.map((j, i) => (
                      <li key={j.title} className="rise flex gap-3 rounded-xl border border-line bg-bg p-3.5" style={{ animationDelay: `${i * 120}ms` }}>
                        <CompanyLogo name={j.company} domain={j.domain} size={36} />
                        <div className="min-w-0">
                          <p className="text-caption text-muted">{j.company} <span className="font-mono text-accent">[{i + 1}]</span></p>
                          <p className="text-small font-semibold leading-snug text-ink">{j.title}</p>
                          <p className="mt-0.5 text-caption text-muted">{j.meta}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
        <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 text-caption text-faint">
          <span>Example session with real jobs; the live agent may answer differently.</span>
          {t >= T_END && (
            <button onClick={() => { setT(0); setRun((r) => r + 1); }} className="shrink-0 rounded-md px-2 py-1 text-muted hover:text-ink">
              Replay
            </button>
          )}
        </div>
      </div>
    </div>
  );
}


/** How many jobs survive each stage. Log-scale bars, so 10 is still visible next to 12,648. */
export function Funnel() {
  const s = useStats();
  const read = s?.open_jobs ?? 12648;
  const rows: [string, number, string][] = [
    ["Open roles read today", read, `from ${s?.companies ?? 112} company job boards`],
    ["Left after the rules", s ? s.in_pool + s.unclear : 262, "senior, other countries and placeholders set aside"],
    ["Fit interns and freshers", s?.in_pool ?? 150, "after an AI read the unclear ones"],
    ["Ranked for you", 10, "by meaning, with your dealbreakers applied"],
  ];
  const max = Math.log10(read);
  return (
    <ol className="space-y-7">
      {rows.map(([label, n, note], i) => (
        <li key={label} className="reveal" style={{ transitionDelay: `${i * 100}ms` }}>
          <div className="flex items-baseline justify-between gap-4">
            <span className="text-body font-medium text-ink">{label}</span>
            <span className="text-lead font-semibold tabular-nums text-ink">{i === 3 ? "top 10" : fmt(n)}</span>
          </div>
          <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-surface-2">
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
    <div className="rounded-2xl border border-line bg-surface p-7">
      <h3 className="text-h3 font-semibold tracking-tight">Measured, not claimed</h3>
      <p className="mt-2 text-small text-muted">
        Ranking quality (nDCG@10, 0 to 1) on hand-graded test personas, as each stage was added.
      </p>
      <dl className="mt-6 space-y-3">
        {steps.map(([label, v], i) => (
          <div key={label} className="flex items-baseline justify-between gap-4 border-b border-line pb-3 last:border-0">
            <dt className="text-small text-muted">{label}</dt>
            <dd className={`font-mono text-body tabular-nums ${i === 2 ? "text-accent" : "text-ink"}`}>
              {v == null ? "…" : v.toFixed(2)}
            </dd>
          </div>
        ))}
        <div className="flex items-baseline justify-between gap-4 pt-1">
          <dt className="text-small text-muted">Agent checks passed</dt>
          <dd className="font-mono text-body tabular-nums text-ink">{agentScore ? `${agentScore[1]}/${agentScore[2]}` : "…"}</dd>
        </div>
      </dl>
      <Link href="/eval" className="mt-6 inline-block text-small text-ink underline underline-offset-4 hover:text-accent">
        See the full evaluation
      </Link>
    </div>
  );
}
