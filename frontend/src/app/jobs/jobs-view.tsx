"use client";

import { useCallback, useEffect, useState } from "react";
import { ChatPanel } from "@/components/chat-panel";
import { JobCard, JobCardSkeleton } from "@/components/job-card";
import { JobDrawer } from "@/components/job-drawer";
import { ErrorNote } from "@/components/ui";
import { api, type ApiError, type Job, type Pref } from "@/lib/api";
import { useUserId } from "@/lib/user";

const KIND_LABEL: Record<string, string> = {
  exclude_word: "No",
  exclude_company: "Not at",
  city: "Only",
  level: "Level",
  like: "Prefers",
};

export function JobsView() {
  const user = useUserId();
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Pref[]>([]);
  const [actionError, setActionError] = useState<string | null>(null);
  const [openJob, setOpenJob] = useState<number | null>(null);
  // on phones the agent is the first thing you see; search is one tap away
  const [tab, setTab] = useState<"jobs" | "chat">("chat");
  const [hasResume, setHasResume] = useState<boolean | null>(null);
  useEffect(() => { api.me(user).then((m) => setHasResume(m.has_resume)).catch(() => {}); }, [user]);
  const [version, setVersion] = useState(0); // bump to re-run the search (e.g. a filter changed)

  // Each result remembers which search it answers; a result for an older search
  // simply counts as "still loading", so no state needs resetting when the search changes.
  const key = `${query}|${version}`;
  const [result, setResult] = useState<{ key: string; jobs?: Job[]; error?: string } | null>(null);
  useEffect(() => {
    let live = true;
    api.search(user, query)
      .then((r) => { if (live) { setResult({ key, jobs: r.jobs }); setFilters(r.filters); } })
      .catch((e: ApiError) => live && setResult({ key, error: e.message }));
    return () => { live = false; };
  }, [user, query, key]);
  const jobs = result?.key === key ? result.jobs ?? null : null;
  const error = (result?.key === key ? result.error : null) ?? actionError;

  // The agent may have saved or removed a preference: re-run the search if the set changed.
  const filterKey = filters.map((p) => p.id).join();
  const onPrefsChange = useCallback((prefs: Pref[]) => {
    if (prefs.map((p) => p.id).join() !== filterKey) {
      setFilters(prefs);
      setVersion((v) => v + 1);
    }
  }, [filterKey]);

  async function removeFilter(id: number) {
    try {
      await api.forgetPref(user, id);
      setVersion((v) => v + 1);
    } catch (e) {
      setActionError((e as ApiError).message);
    }
  }

  const closeDrawer = useCallback(() => setOpenJob(null), []);

  return (
    <>
      <div className="mb-6 flex gap-1 rounded-lg border border-line bg-surface p-1 lg:hidden" role="tablist">
        {(["chat", "jobs"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`flex-1 rounded-md py-2 text-sm ${tab === t ? "bg-surface-2 font-medium text-ink" : "text-muted"}`}>
            {t === "jobs" ? "Search jobs" : "Ask the agent"}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_440px]">
        <div className={`min-w-0 ${tab === "jobs" ? "" : "hidden lg:block"}`}>
          <h1 className="text-h2 font-semibold tracking-tight">
            {query ? "Best matches" : "Newest jobs"}
          </h1>
          <p className="mt-2 text-sm text-muted">
            {query ? <>for &ldquo;{query}&rdquo;</> : "Newest openings for interns and freshers in India or remote"}
            {jobs && <> · {jobs.length} shown</>}
          </p>

          <form onSubmit={(e) => { e.preventDefault(); setQuery(input.trim()); }}
            className="mt-6 flex items-center gap-2 rounded-lg border border-line bg-surface p-1.5 pl-4 focus-within:border-line-strong">
            <label htmlFor="q" className="sr-only">Search jobs</label>
            <input id="q" value={input} onChange={(e) => setInput(e.target.value)}
              placeholder="Describe the job you want, e.g. backend internship with Python"
              className="h-10 min-w-0 flex-1 bg-transparent text-sm placeholder:text-muted focus:outline-none" />
            <button className="h-10 shrink-0 rounded-md bg-accent px-5 text-sm font-medium text-accent-ink hover:bg-accent-hover">Search</button>
          </form>

          {filters.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted">Your dealbreakers:</span>
              {filters.map((p) => (
                <span key={p.id} title={`You said: "${p.said}"`}
                  className="inline-flex items-center gap-1 rounded-md border border-line-strong bg-surface-2 py-0.5 pl-2.5 pr-1 text-ink">
                  {KIND_LABEL[p.kind] ?? p.kind} {p.value}
                  <button onClick={() => removeFilter(p.id)} aria-label={`Remove ${p.kind} ${p.value}`}
                    className="rounded px-1.5 text-muted hover:bg-surface hover:text-ink">×</button>
                </span>
              ))}
            </div>
          )}

          <div className="mt-6 space-y-3">
            {error && (
              <div className="space-y-2">
                <ErrorNote>{error}</ErrorNote>
                <button onClick={() => { setActionError(null); setVersion((v) => v + 1); }}
                  className="rounded-full border border-line-strong px-4 py-1.5 text-sm hover:border-line-strong">
                  Try again
                </button>
              </div>
            )}
            {!jobs && !error && Array.from({ length: 5 }, (_, i) => <JobCardSkeleton key={i} />)}
            {jobs?.length === 0 && (
              <p className="rounded-2xl border border-dashed border-line-strong p-8 text-center text-sm text-muted">
                No jobs match. Try fewer words, or remove a dealbreaker above.
              </p>
            )}
            {jobs?.map((j) => <JobCard key={j.id} job={j} onOpen={setOpenJob} />)}
          </div>
        </div>

        <div className={`min-w-0 ${tab === "chat" ? "" : "hidden lg:block"} lg:sticky lg:top-24 lg:h-[calc(100svh-8rem)]`}>
          <div className="h-[calc(100svh-11rem)] min-h-[26rem] lg:h-full">
            <ChatPanel user={user} hasResume={hasResume} onOpenJob={setOpenJob} onPrefsChange={onPrefsChange} />
          </div>
        </div>
      </div>

      {openJob != null && <JobDrawer key={openJob} jobId={openJob} user={user} onClose={closeDrawer} />}
    </>
  );
}
