"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ChatPanel } from "@/components/chat-panel";
import { JobCard, JobCardSkeleton } from "@/components/job-card";
import { JobDrawer } from "@/components/job-drawer";
import { ErrorNote } from "@/components/ui";
import { api, type ApiError, type Job, type Pref, type Stats } from "@/lib/api";
import { useUserId } from "@/lib/user";

const KIND_LABEL: Record<string, string> = {
  exclude_word: "No",
  exclude_company: "Not at",
  city: "Only",
  level: "Level",
  like: "Prefers",
};

/** The agent page. The conversation is the page; "Browse all" is the plain list for people
 *  who'd rather scroll. Both share the same dealbreakers and the same job drawer. */
export function JobsView() {
  const user = useUserId();
  const params = useSearchParams();
  // a question typed on the landing page; read once, then dropped from the address bar so a
  // reload doesn't ask it again
  const [initialPrompt] = useState(() => params.get("q")?.trim() || undefined);
  useEffect(() => {
    if (initialPrompt) window.history.replaceState(null, "", window.location.pathname);
  }, [initialPrompt]);

  const [view, setView] = useState<"agent" | "browse">(params.get("view") === "browse" ? "browse" : "agent");
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Pref[]>([]);
  const [actionError, setActionError] = useState<string | null>(null);
  const [openJob, setOpenJob] = useState<number | null>(null);
  const [hasResume, setHasResume] = useState<boolean | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  useEffect(() => { api.me(user).then((m) => setHasResume(m.has_resume)).catch(() => {}); }, [user]);
  useEffect(() => { api.stats().then(setStats).catch(() => {}); }, []);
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
      setFilters((f) => f.filter((p) => p.id !== id));
      setVersion((v) => v + 1);
    } catch (e) {
      setActionError((e as ApiError).message);
    }
  }

  const closeDrawer = useCallback(() => setOpenJob(null), []);
  const logos = stats?.company_logos ?? [];

  return (
    <>
      <div className="mb-4 flex items-center justify-center">
        <div className="inline-flex gap-1 rounded-xl border border-line bg-surface p-1" role="tablist" aria-label="View">
          {([["agent", "Ask the agent"], ["browse", "Browse all jobs"]] as const).map(([v, label]) => (
            <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}
              className={`rounded-lg px-4 py-1.5 text-small transition-colors ${view === v ? "bg-surface-2 font-medium text-ink shadow-sm" : "text-muted hover:text-ink"}`}>
              {label}
              {v === "browse" && stats && <span className="ml-1.5 text-faint">{stats.in_pool}</span>}
            </button>
          ))}
        </div>
      </div>

      {/* the chat stays mounted while browsing, so the conversation survives a look at the list */}
      <div className={view === "agent" ? "h-[calc(100svh-9.5rem)] min-h-[30rem]" : "hidden"}>
        <ChatPanel user={user} hasResume={hasResume} onOpenJob={setOpenJob} onPrefsChange={onPrefsChange}
          filters={filters} onRemoveFilter={removeFilter} initialPrompt={initialPrompt} logos={logos} />
      </div>

      {view === "browse" && (
        <div className="mx-auto max-w-3xl pb-16">
          <h1 className="text-h2 font-semibold tracking-tight">{query ? "Best matches" : "Newest jobs"}</h1>
          <p className="mt-2 text-body text-muted">
            {query ? <>for &ldquo;{query}&rdquo;</> : "Newest openings for interns and freshers in India or remote"}
            {jobs && <> · {jobs.length} shown</>}
          </p>

          <form onSubmit={(e) => { e.preventDefault(); setQuery(input.trim()); }}
            className="prompt-glow mt-6 flex items-center gap-2 rounded-2xl border border-line-strong bg-surface p-2 pl-4">
            <label htmlFor="q" className="sr-only">Search jobs</label>
            <input id="q" value={input} onChange={(e) => setInput(e.target.value)}
              placeholder="Describe the job you want, e.g. backend internship with Python"
              className="h-11 min-w-0 flex-1 bg-transparent text-body placeholder:text-faint focus:outline-none focus-visible:outline-none" />
            <button className="h-11 shrink-0 rounded-xl bg-accent px-5 text-small font-semibold text-accent-ink hover:bg-accent-hover">Search</button>
          </form>

          {filters.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-1.5 text-small">
              <span className="text-faint">Your dealbreakers:</span>
              {filters.map((p) => (
                <span key={p.id} title={`You said: "${p.said}"`}
                  className="inline-flex items-center gap-1 rounded-full border border-accent/25 bg-accent-soft py-0.5 pl-2.5 pr-1 text-accent">
                  {KIND_LABEL[p.kind] ?? p.kind} {p.value}
                  <button onClick={() => removeFilter(p.id)} aria-label={`Remove ${p.kind} ${p.value}`}
                    className="grid h-5 w-5 place-items-center rounded-full text-accent/70 hover:bg-accent/15 hover:text-accent">×</button>
                </span>
              ))}
            </div>
          )}

          <div className="mt-8 space-y-3">
            {error && (
              <div className="space-y-2">
                <ErrorNote>{error}</ErrorNote>
                <button onClick={() => { setActionError(null); setVersion((v) => v + 1); }}
                  className="rounded-full border border-line-strong px-4 py-1.5 text-small hover:border-line-strong">
                  Try again
                </button>
              </div>
            )}
            {!jobs && !error && Array.from({ length: 5 }, (_, i) => <JobCardSkeleton key={i} />)}
            {jobs?.length === 0 && (
              <p className="rounded-2xl border border-dashed border-line-strong p-8 text-center text-small text-muted">
                No jobs match. Try fewer words, or remove a dealbreaker above.
              </p>
            )}
            {jobs?.map((j) => <JobCard key={j.id} job={j} onOpen={setOpenJob} />)}
          </div>
        </div>
      )}

      {openJob != null && <JobDrawer key={openJob} jobId={openJob} user={user} onClose={closeDrawer} />}
    </>
  );
}
