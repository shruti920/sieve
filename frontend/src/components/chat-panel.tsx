"use client";

import Link from "next/link";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, type ChatReply, type Job, type Pref } from "@/lib/api";
import { RingMark } from "./ring-mark";
import { ErrorNote, levelText } from "./ui";

type Msg =
  | { role: "user"; text: string }
  | { role: "assistant"; reply: ChatReply }
  | { role: "error"; text: string };

const STARTERS = [
  "I never want sales roles. Find me backend internships.",
  "Which internships accept 2027 graduates?",
  "Why don't I see any senior jobs at Rubrik?",
];

const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The agent, as a terminal you can watch: your line, the tools it really called (with
 *  timings), the answer streaming in, then the jobs it cited as cards. Nothing here is
 *  decoration: every log line is a real step from the server's trace. */
export function ChatPanel({ user, hasResume, onOpenJob, onPrefsChange }: {
  user: string;
  hasResume: boolean | null;
  onOpenJob: (id: number) => void;
  onPrefsChange: (prefs: Pref[]) => void;
}) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busySince, setBusySince] = useState<number | null>(null);
  const [fresh, setFresh] = useState(true); // next message starts a new server-side conversation
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const busy = busySince != null;

  // braces matter: scrollIntoView returns a Promise in newer browsers, and an effect may only return a cleanup
  useEffect(() => {
    if (msgs.length) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); // not on an empty chat
  }, [msgs, busy]);

  async function send(message: string) {
    const m = message.trim();
    if (!m || busy) return;
    setText("");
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
      inputRef.current?.focus();
    }
  }

  return (
    <section aria-label="Ask Sieve" className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border border-line bg-surface">
      <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
        <span className="flex min-w-0 items-center gap-2 whitespace-nowrap text-small font-semibold">
          <RingMark size={20} spinning={busy} /> sieve-agent
          <span className="ml-1 hidden items-center gap-1.5 font-normal text-muted min-[380px]:flex">
            <span className={`h-1.5 w-1.5 rounded-full ${busy ? "bg-unclear" : "bg-fit"}`} />
            {busy ? "working" : "ready"}
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-1 text-caption">
          <Link href="/profile" className="rounded-md px-2 py-1 text-muted hover:text-ink"
            title={hasResume ? "Your resume is saved" : "Add your resume to judge fit"}>
            resume {hasResume ? "✓" : "+"}
          </Link>
          {msgs.length > 0 && (
            <button onClick={() => { setMsgs([]); setFresh(true); }} className="rounded-md px-2 py-1 text-muted hover:text-ink">
              new
            </button>
          )}
        </span>
      </div>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto overflow-x-hidden px-4 py-5 text-small" aria-live="polite">
        {msgs.length === 0 && (
          <div>
            <p className="text-h3 font-semibold text-ink">What are you looking for?</p>
            <p className="mt-2 text-muted">
              Say what you want and what you never want. Lasting dealbreakers are saved, in your words, and applied to
              every search.
            </p>
            <div className="mt-5 grid grid-cols-1 gap-1">
              {STARTERS.map((s) => (
                <button key={s} onClick={() => send(s)}
                  className="group flex gap-2 rounded-md px-2 py-2 text-left text-muted transition-colors hover:bg-surface-2 hover:text-ink">
                  <span className="text-accent">›</span>{s}
                </button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) =>
          m.role === "user" ? (
            <p key={i} className="flex gap-2 text-ink"><span className="text-accent">›</span><span className="min-w-0 break-words">{m.text}</span></p>
          ) : m.role === "error" ? (
            <ErrorNote key={i}>{m.text}</ErrorNote>
          ) : (
            <AssistantMessage key={i} reply={m.reply} onOpenJob={onOpenJob} />
          ),
        )}
        {busySince != null && <Working since={busySince} />}
        <div ref={endRef} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="border-t border-line p-3">
        <label htmlFor="chat-input" className="sr-only">Message Sieve</label>
        <div className="flex items-end gap-2 rounded-lg border border-line bg-black py-1.5 pl-3 pr-1.5 focus-within:border-line-strong">
          <span aria-hidden className="pb-2.5 text-small text-accent">›</span>
          <textarea id="chat-input" ref={inputRef} rows={2} value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }}
            placeholder="only Bengaluru or remote, and I like fintech"
            className="min-h-[44px] min-w-0 flex-1 resize-none bg-transparent py-2 text-small placeholder:text-faint focus:outline-none" />
          <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-md bg-accent text-body font-semibold text-accent-ink transition-colors hover:bg-accent-hover disabled:opacity-30">
            ↵
          </button>
        </div>
        <p className="mt-2 hidden text-caption text-faint sm:block">Enter to send · Shift+Enter for a new line</p>
      </form>
    </section>
  );
}

/** While the agent works: the turning mark and an honest elapsed-time counter. */
function Working({ since }: { since: number }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 100);
    return () => window.clearInterval(id);
  }, []);
  return (
    <p role="status" className="flex items-center gap-2 text-muted">
      <RingMark size={16} spinning />
      working · {((now - since) / 1000).toFixed(1)}s
      <span className="text-faint">(free AI models take 3 to 20 s)</span>
    </p>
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

  return (
    <div className="space-y-3">
      {reply.steps.length > 0 && (
        <ul className="space-y-1 border-l border-line-strong pl-3 text-caption text-muted">
          {reply.steps.map((s, i) =>
            t >= i * STEP_MS ? (
              <li key={i} className="break-words">
                <span className="text-ink">→ {s.tool}</span>
                <span className="text-faint">({shortArgs(s.args)})</span>{" "}
                {s.ok ? <span className="text-fit">✓</span> : <span className="text-unclear">✗</span>}{" "}
                <span className="text-faint">{s.ms} ms</span>
              </li>
            ) : null,
          )}
        </ul>
      )}
      {t >= answerStart && (
        <div className={streaming ? "caret" : ""}>
          <AnswerText text={partial} order={order} jobs={reply.jobs} onOpenJob={onOpenJob} />
        </div>
      )}
      {t >= end && order.length > 0 && (
        <ol className="grid grid-cols-1 gap-2">
          {order.map((id, i) => {
            const job = reply.jobs[id];
            if (!job) return null;
            return (
              <li key={id} className="rise" style={{ animationDelay: `${i * 70}ms` }}>
                <button onClick={() => onOpenJob(Number(id))}
                  className="flex w-full gap-3 rounded-lg border border-line bg-black p-3 text-left transition-colors hover:border-line-strong">
                  <span className="text-caption text-accent">[{i + 1}]</span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-ink">{job.title}</span>
                    <span className="mt-0.5 block truncate text-caption text-muted">
                      {job.company} · {job.location || "location not given"} · {levelText(job)}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
      {t >= end && (
        <p className="text-caption text-faint">
          {reply.seconds}s · {reply.steps.length} tool call{reply.steps.length === 1 ? "" : "s"}
          {reply.invented_ids.length > 0 && (
            <span className="text-unclear"> · removed {reply.invented_ids.length} job reference(s) no tool returned</span>
          )}
        </p>
      )}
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
            <li key={i} className="flex gap-2"><span className="text-faint">-</span><span className="min-w-0">{inline(l, order, jobs, onOpenJob)}</span></li>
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
  return <div className="space-y-2 text-ink">{blocks}</div>;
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
          className="mx-0.5 rounded px-0.5 text-caption text-accent underline-offset-2 hover:underline">
          [{n}]
        </button>
      );
    }
    if (part === "[unverified job removed]")
      return <span key={i} className="text-caption text-unclear">[unverified job removed]</span>;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}
