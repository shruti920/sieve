import type { ReactNode } from "react";
import type { Job } from "@/lib/api";
import { RingLoader } from "./ring-mark";

export function Badge({ children, tone = "neutral", title }: {
  children: ReactNode;
  tone?: "neutral" | "accent" | "fit" | "unclear" | "aside";
  title?: string;
}) {
  const tones = {
    neutral: "bg-surface-2 text-muted",
    accent: "bg-accent-soft text-accent",
    fit: "bg-fit-soft text-fit",
    unclear: "bg-unclear-soft text-unclear",
    aside: "bg-aside-soft text-aside",
  };
  return (
    <span title={title} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>
      {children}
    </span>
  );
}

const LEVELS: Record<string, string> = {
  intern: "Internship",
  entry: "Entry level",
  mid: "Mid level",
  senior: "Senior",
  lead_plus: "Lead / manager",
  unknown: "Level not stated",
};

export function levelText(job: Pick<Job, "level" | "min_years">): string {
  // no level word in the title, but the posting states the years: say that, not "not stated"
  if (job.level === "unknown" && job.min_years != null)
    return job.min_years === 0 ? "Freshers welcome · 0 yrs" : `${job.min_years}+ yrs experience`;
  const base = LEVELS[job.level] ?? job.level;
  return job.min_years != null && job.level !== "intern" ? `${base} · ${job.min_years}+ yrs` : base;
}

export function JobBadges({ job }: { job: Job }) {
  const unstated = job.level === "unknown" && job.min_years == null;
  return (
    <div className="flex flex-wrap gap-1.5">
      <Badge tone={job.level === "intern" ? "accent" : unstated ? "unclear" : "neutral"}
        title={job.evidence.years ?? job.evidence.level}>
        {levelText(job)}
      </Badge>
      {job.work_mode !== "unknown" && <Badge>{cap(job.work_mode)}</Badge>}
      {job.status === "unclear" && (
        <Badge tone="unclear" title="Sieve couldn't confirm this job is open to freshers or to people in India">
          Unclear fit
        </Badge>
      )}
      {job.status === "set_aside" && <Badge tone="aside">Set aside</Badge>}
      {job.eligibility && job.eligibility.grad_years.length > 0 && (
        <Badge tone="neutral" title={`"${job.eligibility.quote}"`}>
          Batch {job.eligibility.grad_years.join(", ")}
        </Badge>
      )}
      {job.dates && (job.dates.months || job.dates.start) && (
        <Badge tone="neutral" title={`"${job.dates.quote}"`}>
          {[job.dates.months ? `${job.dates.months} months` : "", job.dates.start].filter(Boolean).join(", from ")}
        </Badge>
      )}
    </div>
  );
}

const EVIDENCE_LABEL: Record<string, string> = { location: "Location", level: "Level", years: "Experience" };

/** The evidence strings are written for logs ("the LLM found nothing either"); say it plainly for people. */
export function plain(evidence: string): string {
  return cap(
    evidence
      .replace(/\bthe LLM found nothing either\b/, "an AI read the posting and found nothing either")
      .replace(/\bLLM said\b/, "an AI said")
      .replace(/^no level in title and no years stated/, "the posting doesn't say what experience it needs"),
  );
}

/** One short sentence for a job card: why it is in the list. */
export function whyLine(job: Job): string {
  const level = job.evidence.level ?? "";
  if (job.level === "intern") return "It's an internship.";
  if (job.min_years != null) return job.min_years === 0 ? "Open to freshers (0 years asked)." : `Asks for ${job.min_years}+ years of experience.`;
  const title = level.match(/^title contains '(.+)'$/);
  if (title) return `The title says “${title[1]}”.`;
  if (level.startsWith("LLM read:")) return "The posting states its level (read by AI, quote checked).";
  return "The posting doesn't say what experience it needs.";
}

/** "Every yes and every no has a reason": the evidence behind each fact, and who decided it. */
export function EvidenceList({ job }: { job: Job }) {
  const entries = Object.entries(job.evidence);
  if (!entries.length) return null;
  return (
    <ul className="space-y-1.5 text-sm">
      {entries.map(([k, v]) => {
        const fromLlm = v.startsWith("LLM read:");
        return (
          <li key={k} className="flex gap-2">
            <span className="w-20 shrink-0 text-muted">{EVIDENCE_LABEL[k] ?? cap(k)}</span>
            <span>
              {fromLlm ? (
                <>
                  <q className="italic">{v.replace(/^LLM read:\s*"?|"$/g, "")}</q>{" "}
                  <span className="text-xs text-muted">(read by AI, quote checked against the posting)</span>
                </>
              ) : (
                plain(v)
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Every loading state uses the turning ring mark (the logo). */
export function Spinner({ label = "Loading" }: { label?: string }) {
  return <RingLoader label={label} />;
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg border border-aside/30 bg-aside-soft px-3 py-2 text-sm text-aside">
      {children}
    </p>
  );
}

export function cap(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}
