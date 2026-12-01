import type { Job } from "@/lib/api";
import { JobBadges, whyLine } from "./ui";

export function JobCard({ job, onOpen }: { job: Job; onOpen: (id: number) => void }) {
  return (
    <article className="border border-line bg-surface group relative rounded-xl p-5 transition-colors hover:border-line-strong">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-body font-semibold leading-snug">
            <button onClick={() => onOpen(job.id)} className="text-left transition-colors hover:text-accent focus-visible:text-accent">
              {job.title}
            </button>
          </h3>
          <p className="mt-1 truncate text-sm text-muted">
            <span className="text-ink">{job.company}</span> · {job.location || "Location not given"}
          </p>
        </div>
        {job.url && (
          <a href={job.url} target="_blank" rel="noopener noreferrer"
            className="shrink-0 rounded-md border border-line px-2.5 py-1 text-xs text-muted transition-colors hover:border-line-strong hover:text-ink">
            Posting ↗
          </a>
        )}
      </div>
      <div className="mt-3"><JobBadges job={job} /></div>
      <p className="mt-3 line-clamp-1 text-xs text-muted">{whyLine(job)}</p>
    </article>
  );
}

export function JobCardSkeleton() {
  return (
    <div className="border border-line bg-surface animate-pulse rounded-xl p-5">
      <div className="h-4 w-2/3 rounded bg-surface-2" />
      <div className="mt-2 h-3 w-1/2 rounded bg-surface-2" />
      <div className="mt-4 h-5 w-1/3 rounded-full bg-surface-2" />
    </div>
  );
}
