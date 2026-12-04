"use client";

import Link from "next/link";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, type ChatReply, type Job, type Pref } from "@/lib/api";
import { CompanyLogo } from "./company-logo";
import { JobCard } from "./job-card";
import { RingMark } from "./ring-mark";
import { ErrorNote } from "./ui";

type Msg =
  | { role: "user"; text: string }
  | { role: "assistant"; reply: ChatReply }
  | { role: "error"; text: string };

export const STARTERS: { label: string; prompt: string }[] = [
  { label: "Backend internships, no sales", prompt: "I never want sales roles. Find me backend internships." },
  { label: "Open to the 2027 batch", prompt: "Which internships accept 2027 graduates?" },
  { label: "Remote roles for freshers", prompt: "Show me remote jobs open to freshers with 0 years of experience." },
  { label: "Why no senior jobs at Rubrik?", prompt: "Why don't I see any senior jobs at Rubrik?" },
];

const KIND_LABEL: Record<string, string> = {
  exclude_word: "No",
  exclude_company: "Not at",
  city: "Only",
  level: "Level",
  like: "Prefers",
};

const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

type Logo = { name: string; domain: string | null };

/** The agent, as a full-page conversation. Before the first message: one big question, a
 *  prompt box, suggestions, and the companies it reads. After: your messages on the right;
 *  Sieve's on the left with the tools it really called (from the server's trace), the
 *  answer, then the jobs it cited as cards. */
export function ChatPanel({ user, hasResume, onOpenJob, onPrefsChange, filters, onRemoveFilter, initialPrompt, logos }: {
  user: string;
  hasResume: boolean | null;
  onOpenJob: (id: number) => void;
  onPrefsChange: (prefs: Pref[]) => void;
  filters: Pref[];
  onRemoveFilter: (id: number) => void;
  initialPrompt?: string;
  logos: Logo[];
}) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [busySince, setBusySince] = useState<number | null>(null);
  const [fresh, setFresh] = useState(true); // next message starts a new server-side conversation
  const scroller = useRef<HTMLDivElement>(null);
  const sentInitial = useRef(false);
  const busy = busySince != null;
  const empty = msgs.length === 0 && !busy;

  // scroll the conversation itself, never the page (scrollIntoView would move the window too)
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: reducedMotion() ? "auto" : "smooth" });
  }, [msgs, busy]);

  async function send(message: string) {
    const m = message.trim();
    if (!m || busy) return;
    setMsgs((x) => [...x, { role: "user", text: m }]);
    setBusySince(Date.now());
    try {
      const reply = await api.chat(user, m, fresh);
      setFresh(false);
      setMsgs((x) => [...x, { role: "assistant", reply }]);
      onPrefsChange(reply.prefs);
    } catch (e) {
      setMsgs((x) => [...x, { role: "error", text: (e as ApiError).message }]);
    } finally {
      setBusySince(null);
    }
  }

  // a question typed on the landing page arrives as ?q=...: ask it once
  useEffect(() => {
    if (!initialPrompt || sentInitial.current) return;
    sentInitial.current = true;
    send(initialPrompt);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once, for the prompt we arrived with
  }, [initialPrompt]);

  const toolbar = (
    <div className="flex items-center gap-1 text-small">
      <Link href="/profile" className="rounded-lg px-2.5 py-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-ink"
        title={hasResume ? "Your resume is saved" : "Add your resume so Sieve can judge your fit"}>
        {hasResume ? "Resume ✓" : "+ Add resume"}
      </Link>
      {msgs.length > 0 && (
        <button onClick={() => { setMsgs([]); setFresh(true); }}
          className="rounded-lg px-2.5 py-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-ink">
          New chat
        </button>
      )}
    </div>
  );

  if (empty) {
    return (
      // scrolls when it doesn't fit (phones); my-auto centres it without clipping the top
      <section aria-label="Ask Sieve" className="flex h-full flex-col overflow-y-auto">
        <div className="flex justify-end">{toolbar}</div>
        <div className="mx-auto my-auto w-full max-w-2xl py-6">
          <div className="rise flex justify-center"><RingMark size={44} /></div>
          <h2 className="rise mt-6 text-center text-[2rem] font-semibold leading-tight tracking-tight sm:text-[2.5rem]" style={{ animationDelay: "60ms" }}>
            What job are you looking for?
          </h2>
          <p className="rise mx-auto mt-3 max-w-[52ch] text-center text-body text-muted" style={{ animationDelay: "120ms" }}>
            Describe it in your own words. Sieve searches today&apos;s openings, shows every step, and remembers your
            dealbreakers.
          </p>
          <div className="rise mt-8" style={{ animationDelay: "180ms" }}>
            <Composer onSend={send} busy={busy} large autoFocus />
          </div>
          <div className="rise mt-4 flex flex-wrap justify-center gap-2" style={{ animationDelay: "240ms" }}>
            {STARTERS.map((s) => (
              <button key={s.label} onClick={() => send(s.prompt)}
                className="rounded-full border border-line bg-surface px-3.5 py-1.5 text-small text-muted transition-colors hover:border-line-strong hover:text-ink">
                {s.label}
              </button>
            ))}
          </div>
          <Remembered filters={filters} onRemove={onRemoveFilter} className="mt-6 justify-center" />
          {logos.length > 0 && (
            <div className="rise mt-12" style={{ animationDelay: "300ms" }}>
              <p className="text-center text-caption text-faint">Reading today&apos;s open roles at</p>
              <ul className="mt-3 flex flex-wrap justify-center gap-2">
                {logos.slice(0, 12).map((l) => (
                  <li key={l.name} title={l.name}><CompanyLogo name={l.name} domain={l.domain} size={28} /></li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Conversation with Sieve" className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 pb-2">
        <span className="flex items-center gap-2 text-small text-muted">
          <span className={`h-1.5 w-1.5 rounded-full ${busy ? "animate-pulse bg-unclear" : "bg-fit"}`} />
          {busy ? "Sieve is working" : "Sieve agent"}
        </span>
        {toolbar}
      </div>

      <div ref={scroller} className="-mx-4 min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4" aria-live="polite">
        <div className="mx-auto max-w-3xl space-y-8 py-6">
          {msgs.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-surface-2 px-4 py-2.5 text-body text-ink">
                  {m.text}
                </p>
              </div>
            ) : m.role === "error" ? (
              <ErrorNote key={i}>{m.text}</ErrorNote>
            ) : (
              <AssistantMessage key={i} reply={m.reply} onOpenJob={onOpenJob} />
            ),
          )}
          {busySince != null && <Working since={busySince} />}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl pt-3">
        <Remembered filters={filters} onRemove={onRemoveFilter} className="mb-2" />
        <Composer onSend={send} busy={busy} />
        <p className="mt-2 hidden text-center text-caption text-faint sm:block">
          Sieve can be wrong. Every job links to its real posting: check it before you apply.
        </p>
      </div>
    </section>
  );
}

/** The dealbreakers the agent has saved, in the user's words, removable in one click. */
function Remembered({ filters, onRemove, className = "" }: { filters: Pref[]; onRemove: (id: number) => void; className?: string }) {
  if (!filters.length) return null;
  return (
    <div className={`flex flex-wrap items-center gap-1.5 text-small ${className}`}>
      <span className="text-faint">Remembered:</span>
      {filters.map((p) => (
        <span key={p.id} title={`You said: "${p.said}"`}
          className="inline-flex items-center gap-1 rounded-full border border-accent/25 bg-accent-soft py-0.5 pl-2.5 pr-1 text-accent">
          {KIND_LABEL[p.kind] ?? p.kind} {p.value}
          <button onClick={() => onRemove(p.id)} aria-label={`Forget ${KIND_LABEL[p.kind] ?? p.kind} ${p.value}`}
            className="grid h-5 w-5 place-items-center rounded-full text-accent/70 hover:bg-accent/15 hover:text-accent">×</button>
        </span>
      ))}
    </div>
  );
}

/** The prompt box: grows with the text, Enter sends, Shift+Enter adds a line. */
function Composer({ onSend, busy, large = false, autoFocus = false }: {
  onSend: (text: string) => void;
  busy: boolean;
  large?: boolean;
  autoFocus?: boolean;
}) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [text]);

  useEffect(() => { if (!busy) ref.current?.focus({ preventScroll: true }); }, [busy]);

  function submit() {
    if (!text.trim() || busy) return;
    onSend(text);
    setText("");
  }

  return (
    <form onSubmit={(e) => { e.preventDefault(); submit(); }}
      className={`prompt-glow flex items-end gap-2 rounded-2xl border border-line-strong bg-surface ${large ? "p-2.5 pl-5" : "p-2 pl-4"}`}>
      <label htmlFor="chat-input" className="sr-only">Message Sieve</label>
      <textarea id="chat-input" ref={ref} rows={1} value={text} autoFocus={autoFocus}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }}
        placeholder={large ? "e.g. Frontend internship in Bengaluru, no sales, I like fintech" : "Ask a follow-up, or add a dealbreaker…"}
        className={`min-w-0 flex-1 resize-none bg-transparent text-ink placeholder:text-faint focus:outline-none focus-visible:outline-none ${large ? "min-h-[56px] py-3.5 text-lead" : "min-h-[44px] py-2.5 text-body"}`} />
      <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
        className={`grid shrink-0 place-items-center rounded-xl bg-accent text-accent-ink transition-all hover:bg-accent-hover disabled:bg-surface-2 disabled:text-faint ${large ? "h-12 w-12" : "h-11 w-11"}`}>
        <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M10 16V4M4.5 9.5 10 4l5.5 5.5" />
        </svg>
      </button>
    </form>
  );
}

function Avatar({ spinning = false }: { spinning?: boolean }) {
  return (
    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-line bg-surface">
      <RingMark size={18} spinning={spinning} />
    </span>
  );
}

/** While the agent works: the turning mark and an honest elapsed-time counter. */
function Working({ since }: { since: number }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 100);
    return () => window.clearInterval(id);
  }, []);
  const s = (now - since) / 1000;
  return (
    <div role="status" className="flex items-start gap-3">
      <Avatar spinning />
      <div className="pt-1">
        <p className="shimmer text-body">{s < 3 ? "Reading your request…" : s < 8 ? "Searching today's openings…" : "Checking the postings…"}</p>
        <p className="mt-1 font-mono text-caption text-faint">{s.toFixed(1)}s · free AI models take 3 to 20 s</p>
      </div>
    </div>
  );
}

const STEP_MS = 160;       // one tool line every 160 ms
const MS_PER_CHAR = 7;     // answer streaming speed
const MAX_STREAM_MS = 1400;

/** One agent reply, played back once: tool log, streamed answer, then the cited jobs. */
function AssistantMessage({ reply, onOpenJob }: { reply: ChatReply; onOpenJob: (id: number) => void }) {
  const answerStart = reply.steps.length * STEP_MS + 120;
  const streamMs = Math.min(MAX_STREAM_MS, reply.answer.length * MS_PER_CHAR);
  const end = answerStart + streamMs + 200;
  const [t, setT] = useState(() => (reducedMotion() ? end : 0));

  useEffect(() => {
    if (reducedMotion()) return;
    let raf = 0;
    let start = 0;
    const tick = (now: number) => {
      start ||= now;
      setT(now - start);
      if (now - start < end) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    // animation frames pause in background tabs: never leave a reply half-shown
    const done = window.setTimeout(() => setT(end), end + 300);
    return () => { cancelAnimationFrame(raf); window.clearTimeout(done); };
  }, [end]);

  // jobs in the order the answer first cites them, numbered [1], [2], ...
  const order = [...new Set([...reply.answer.matchAll(/\[job:\s*(\d+)\]/g)].map((m) => m[1]))];
  const shownChars = Math.round(Math.min(1, Math.max(0, t - answerStart) / streamMs) * reply.answer.length);
  const streaming = t >= answerStart && t < answerStart + streamMs;
  const partial = reply.answer.slice(0, shownChars).replace(/\[job:?\s*\d*$/, ""); // hide a half-typed citation
  const cited = order.map((id) => reply.jobs[id]).filter(Boolean);

  return (
    <div className="flex items-start gap-3">
      <Avatar spinning={t < answerStart} />
      <div className="min-w-0 flex-1 space-y-4 pt-1">
        {reply.steps.length > 0 && (
          <details open className="group rounded-xl border border-line bg-surface/60">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3.5 py-2.5 text-small text-muted hover:text-ink">
              <span>
                Used {reply.steps.length} tool{reply.steps.length === 1 ? "" : "s"}
                <span className="text-faint"> · {reply.seconds}s</span>
              </span>
              <span aria-hidden className="text-faint transition-transform group-open:rotate-180">⌄</span>
            </summary>
            <ul className="space-y-1 border-t border-line px-3.5 py-2.5 font-mono text-caption text-muted">
              {reply.steps.map((s, i) =>
                t >= i * STEP_MS ? (
                  <li key={i} className="flex gap-2 break-words">
                    {s.ok ? <span className="text-fit">✓</span> : <span className="text-unclear">✗</span>}
                    <span className="min-w-0 flex-1">
                      <span className="text-ink">{s.tool}</span>
                      <span className="text-faint">({shortArgs(s.args)})</span>
                    </span>
                    <span className="shrink-0 text-faint">{s.ms} ms</span>
                  </li>
                ) : null,
              )}
            </ul>
          </details>
        )}
        {t >= answerStart && (
          <div className={streaming ? "caret" : ""}>
            <AnswerText text={partial} order={order} jobs={reply.jobs} onOpenJob={onOpenJob} />
          </div>
        )}
        {t >= end && cited.length > 0 && (
          <ol className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {cited.map((job, i) => (
              <li key={job.id} className="rise" style={{ animationDelay: `${i * 70}ms` }}>
                <JobCard job={job} onOpen={onOpenJob} compact index={i + 1} />
              </li>
            ))}
          </ol>
        )}
        {t >= end && reply.invented_ids.length > 0 && (
          <p className="text-caption text-unclear">
            Removed {reply.invented_ids.length} job reference(s) that no tool returned.
          </p>
        )}
      </div>
    </div>
  );
}

function shortArgs(raw: string): string {
  try {
    const o = JSON.parse(raw) as Record<string, unknown>;
    const s = Object.values(o).map((v) => (typeof v === "string" ? `"${v}"` : String(v))).join(", ");
    return s.length > 48 ? s.slice(0, 47) + "…" : s;
  } catch {
    return raw.slice(0, 48);
  }
}

/** Renders the agent's text: paragraphs, bullet lists, **bold**, and [job:ID] citations as
 *  numbered references that open the job. No HTML from the model is ever inserted as HTML. */
function AnswerText({ text, order, jobs, onOpenJob }: {
  text: string; order: string[]; jobs: Record<string, Job>; onOpenJob: (id: number) => void;
}) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) {
      blocks.push(
        <ul key={blocks.length} className="space-y-1.5">
          {list.map((l, i) => (
            <li key={i} className="flex gap-2.5"><span className="mt-[0.6em] h-1 w-1 shrink-0 rounded-full bg-faint" /><span className="min-w-0">{inline(l, order, jobs, onOpenJob)}</span></li>
          ))}
        </ul>,
      );
      list = [];
    }
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const bullet = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (bullet) { list.push(bullet[1]); continue; }
    flush();
    if (line) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ""), order, jobs, onOpenJob)}</p>);
  }
  flush();
  return <div className="space-y-3 text-body leading-relaxed text-ink">{blocks}</div>;
}

function inline(s: string, order: string[], jobs: Record<string, Job>, onOpenJob: (id: number) => void): ReactNode[] {
  return s.split(/(\[job:\s*\d+\]|\*\*[^*]+\*\*|\[unverified job removed\])/g).map((part, i) => {
    const cite = part.match(/^\[job:\s*(\d+)\]$/);
    if (cite) {
      const job = jobs[cite[1]];
      const n = order.indexOf(cite[1]) + 1;
      return (
        <button key={i} onClick={() => onOpenJob(Number(cite[1]))}
          title={job ? `${job.title}, ${job.company}` : `Job ${cite[1]}`}
          aria-label={job ? `Open ${job.title}, ${job.company}` : `Open job ${cite[1]}`}
          className="mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-md bg-accent-soft px-1 align-[0.1em] font-mono text-[0.6875rem] text-accent hover:bg-accent/20">
          {n}
        </button>
      );
    }
    if (part === "[unverified job removed]")
      return <span key={i} className="text-caption text-unclear">[unverified job removed]</span>;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}
