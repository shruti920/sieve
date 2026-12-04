import type { Job } from "@/lib/api";
import { CompanyLogo } from "./company-logo";
import { JobBadges, whyLine } from "./ui";

/** One job: whose it is (logo first, so you can scan a list by company), what it is,
 *  the facts as badges, and the one-line reason it is in the list. */
export function JobCard({ job, onOpen, compact = false, index }: {
  job: Job;
  onOpen: (id: number) => void;
  compact?: boolean;
  index?: number; // the [n] the agent's answer cites it by
}) {
  return (
    <article className={`group relative rounded-2xl border border-line bg-surface transition-colors hover:border-line-strong hover:bg-surface-2/60 ${compact ? "p-4" : "p-5"}`}>
      <div className="flex items-start gap-4">
        <CompanyLogo name={job.company} domain={job.domain} size={compact ? 40 : 44} />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-small text-muted">
            <span className="truncate font-medium text-ink">{job.company}</span>
            {index != null && <span className="font-mono text-caption text-accent">[{index}]</span>}
          </p>
          <h3 className="mt-0.5 text-body font-semibold leading-snug">
            {/* the whole card is clickable through this button's ::after */}
            <button onClick={() => onOpen(job.id)}
              className="text-left after:absolute after:inset-0 after:rounded-2xl after:content-[''] focus-visible:outline-none group-hover:text-white">
              {job.title}
            </button>
          </h3>
          <p className="mt-0.5 truncate text-small text-muted">{job.location || "Location not given"}</p>
        </div>
        {job.url && !compact && (
          <a href={job.url} target="_blank" rel="noopener noreferrer"
            className="relative z-10 hidden shrink-0 rounded-lg border border-line px-3 py-1.5 text-small text-muted transition-colors hover:border-line-strong hover:text-ink sm:block">
            Posting ↗
          </a>
        )}
      </div>
      <div className={compact ? "mt-3" : "mt-4 sm:pl-[60px]"}>
        <JobBadges job={job} />
        <p className="mt-2.5 line-clamp-1 text-small text-muted">{whyLine(job)}</p>
      </div>
    </article>
  );
}

export function JobCardSkeleton() {
  return (
    <div className="animate-pulse rounded-2xl border border-line bg-surface p-5">
      <div className="flex gap-4">
        <div className="h-11 w-11 rounded-xl bg-surface-2" />
        <div className="flex-1">
          <div className="h-3 w-1/4 rounded bg-surface-2" />
          <div className="mt-2 h-4 w-2/3 rounded bg-surface-2" />
          <div className="mt-2 h-3 w-1/3 rounded bg-surface-2" />
        </div>
      </div>
    </div>
  );
}
