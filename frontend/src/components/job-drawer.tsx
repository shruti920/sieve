"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Fit, type FitItem, type JobDetail } from "@/lib/api";
import { CompanyLogo } from "./company-logo";
import { RingLoader } from "./ring-mark";
import { Badge, ErrorNote, EvidenceList, JobBadges, Spinner } from "./ui";

const VERDICT: Record<Fit["verdict"], { label: string; tone: "fit" | "accent" | "unclear" | "aside" }> = {
  strong_fit: { label: "Strong fit", tone: "fit" },
  fit: { label: "Fit", tone: "accent" },
  stretch: { label: "Stretch", tone: "unclear" },
  not_a_fit: { label: "Not a fit", tone: "aside" },
};

/** Side panel with everything Sieve knows about one job, and "how well do I fit?". */
export function JobDrawer({ jobId, user, onClose }: { jobId: number; user: string; onClose: () => void }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fit, setFit] = useState<Fit | null>(null);
  const [judging, setJudging] = useState(false);
  const [judgeError, setJudgeError] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  // The parent remounts this drawer per job (key={jobId}), so state starts empty each time.
  useEffect(() => {
    let live = true;
    api.job(jobId).then((j) => live && setJob(j)).catch((e: ApiError) => live && setError(e.message));
    return () => { live = false; };
  }, [jobId]);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function judge() {
    setJudging(true); setJudgeError(null);
    try {
      setFit(await api.judge(user, jobId));
    } catch (e) {
      setJudgeError((e as ApiError).message);
    } finally {
      setJudging(false);
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-label="Job details">
      <button aria-label="Close" onClick={onClose} className="absolute inset-0 bg-black/60 backdrop-blur-sm" tabIndex={-1} />
      <div className="relative flex h-full w-full max-w-xl flex-col overflow-y-auto overflow-x-hidden border-l border-line bg-surface shadow-2xl">
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-surface/80 px-5 py-3 backdrop-blur">
          <span className="text-sm text-muted">Job details</span>
          <button ref={closeRef} onClick={onClose} className="rounded-md border border-line px-3 py-1 text-sm text-muted hover:border-line-strong hover:text-ink">
            Close ✕
          </button>
        </div>

        <div className="relative space-y-7 px-5 py-6">
          {error && <ErrorNote>{error}</ErrorNote>}
          {!job && !error && <Spinner label="Reading the posting" />}
          {job && (
            <>
              <section>
                <div className="flex items-center gap-3">
                  <CompanyLogo name={job.company} domain={job.domain} size={44} />
                  <p className="min-w-0 text-muted"><span className="block font-medium text-ink">{job.company}</span>
                    <span className="block truncate text-small">{job.location || "Location not given"}</span></p>
                </div>
                <h2 className="mt-5 text-[1.75rem] font-semibold leading-tight tracking-tight">{job.title}</h2>
                <div className="mt-3"><JobBadges job={job} /></div>
                {!job.open && <p className="mt-3 text-sm text-aside">This posting has closed.</p>}
                {job.url && (
                  <a href={job.url} target="_blank" rel="noopener noreferrer"
                    className="bg-accent mt-6 inline-flex h-11 items-center gap-2 rounded-xl px-5 text-sm font-medium text-accent-ink hover:bg-accent-hover">
                    Open the posting ↗
                  </a>
                )}
              </section>

              <section>
                <h3 className="mb-3 text-sm font-semibold text-ink">Why Sieve shows it</h3>
                <EvidenceList job={job} />
                {(job.eligibility || job.dates) && (
                  <ul className="mt-3 space-y-1.5 text-sm">
                    {job.eligibility && (
                      <li><span className="text-muted">Eligibility: </span><q className="italic">{job.eligibility.quote}</q></li>
                    )}
                    {job.dates && (
                      <li><span className="text-muted">Dates: </span><q className="italic">{job.dates.quote}</q></li>
                    )}
                  </ul>
                )}
              </section>

              <section className="rounded-xl border border-line bg-surface p-5">
                <div className="flex items-center justify-between gap-3">
                  <h3 className="text-h3 font-semibold tracking-tight">How well do you fit?</h3>
                  {!fit && !judging && (
                    <button onClick={judge}
                      className="bg-accent rounded-md px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover">
                      Judge my fit
                    </button>
                  )}
                </div>
                {judging && (
                  <div className="mt-3">
                    <RingLoader label="Comparing your resume with this posting (5 to 20 s on the free tier)" />
                  </div>
                )}
                {judgeError && (
                  <div className="mt-3">
                    <ErrorNote>{judgeError}</ErrorNote>
                    {judgeError.includes("Profile") && (
                      <Link href="/profile" className="mt-2 inline-block text-sm text-accent underline">Go to Profile</Link>
                    )}
                  </div>
                )}
                {fit && <FitView fit={fit} />}
              </section>

              <section>
                <h3 className="mb-3 text-sm font-semibold text-ink">From the posting</h3>
                <p className="whitespace-pre-line font-read text-[0.9375rem] leading-relaxed text-ink">{job.summary}</p>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function FitView({ fit }: { fit: Fit }) {
  const v = VERDICT[fit.verdict];
  return (
    <div className="mt-3 space-y-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={v.tone}>{v.label}</Badge>
        {fit.grounded != null && (
          <span className="text-xs text-muted">
            {Math.round(fit.grounded * 100)}% of points backed by quotes Sieve found in your resume and the posting
          </span>
        )}
      </div>
      <Items title="Why it fits" items={fit.reasons} sign="+" />
      <Items title="Gaps" items={fit.gaps} sign="−" />
      {fit.to_check.length > 0 && (
        <div>
          <h4 className="mb-1 font-medium">Worth checking</h4>
          <ul className="list-disc space-y-1 pl-5">{fit.to_check.map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
      )}
      <p className="text-xs text-muted">Judged by {fit.model}. AI can be wrong: read the posting before applying.</p>
    </div>
  );
}

function Items({ title, items, sign }: { title: string; items: FitItem[]; sign: string }) {
  if (!items.length) return null;
  return (
    <div>
      <h4 className="mb-1 font-medium">{title}</h4>
      <ul className="space-y-2">
        {items.map((it, i) => (
          <li key={i} className="flex gap-2">
            <span aria-hidden className="w-3 shrink-0 text-muted">{sign}</span>
            <div>
              <p>{it.point}</p>
              {(it.resume_quote || it.job_quote) && (
                <p className="mt-0.5 text-xs text-muted">
                  {it.resume_quote && <>You: <q>{it.resume_quote}</q> </>}
                  {it.job_quote && <>Posting: <q>{it.job_quote}</q> </>}
                  {it.verified ? (
                    <span className="text-fit">✓ quotes found</span>
                  ) : (
                    <span className="text-unclear">quote not found, treat with care</span>
                  )}
                </p>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
