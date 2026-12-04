// Typed client for the Python API (backend/sieve/api.py). Every call goes to /api/*,
// which next.config.ts forwards to the Python server.

export type Evidence = Record<string, string>;

export type Job = {
  id: number;
  title: string;
  company: string;
  domain?: string | null; // the company's website, for its logo
  url: string | null;
  location: string;
  level: string;
  min_years: number | null;
  work_mode: string;
  status: "fits" | "unclear" | "set_aside";
  decided_by: "rules" | "llm";
  evidence: Evidence;
  first_seen: string | null;
  eligibility?: { grad_years: number[]; degree: string; quote: string };
  dates?: { months: number | null; start: string; quote: string };
};

export type JobDetail = Job & { open: boolean; summary: string };

export type Pref = { id: number; kind: string; value: string; said: string };

export type FitItem = { point: string; resume_quote: string; job_quote: string; verified: boolean };

export type Fit = {
  verdict: "strong_fit" | "fit" | "stretch" | "not_a_fit";
  reasons: FitItem[];
  gaps: FitItem[];
  to_check: string[];
  model: string;
  grounded: number | null;
};

export type Step = { tool: string; args: string; ok: boolean; ms: number };

export type ChatReply = {
  answer: string;
  jobs: Record<string, Job>;
  steps: Step[];
  invented_ids: number[];
  seconds: number;
  prefs: Pref[];
};

export type Me = { has_resume: boolean; resume: string | null; prefs: Pref[] };

export type Stats = {
  open_jobs: number;
  in_pool: number;
  set_aside: number;
  unclear: number;
  unclear_level: number;
  pool_interns: number;
  llm_decided: number;
  decided_pct: number;
  companies: number;
  company_names: string[];
  company_logos?: { name: string; domain: string | null }[];
  last_ingest: string | null;
};

export type Report = {
  id: string;
  title: string;
  text: string[];
  notes: string[];
  columns: string[];
  rows: Record<string, string>[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "Can't reach Sieve's server. Is the API running?");
  }
  if (!res.ok) {
    let message = `Something went wrong (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {}
    if (res.status === 500 || res.status === 502 || res.status === 504)
      message = "Sieve's server isn't responding. Is the API running?";
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

const q = (params: Record<string, string | number>) =>
  "?" + new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();

export const api = {
  search: (user: string, query: string) =>
    call<{ jobs: Job[]; filters: Pref[] }>(`/api/search${q({ user, q: query })}`),
  job: (id: number) => call<JobDetail>(`/api/jobs/${id}`),
  judge: (user: string, id: number) =>
    call<Fit>(`/api/jobs/${id}/judge`, { method: "POST", body: JSON.stringify({ user }) }),
  me: (user: string) => call<Me>(`/api/me${q({ user })}`),
  saveResume: (user: string, resume: string, consent: boolean) =>
    call<{ ok: true }>(`/api/me/resume`, {
      method: "PUT",
      body: JSON.stringify({ user, resume, consent }),
    }),
  forgetPref: (user: string, id: number) =>
    call<unknown>(`/api/me/prefs/${id}${q({ user })}`, { method: "DELETE" }),
  deleteMe: (user: string) => call<unknown>(`/api/me${q({ user })}`, { method: "DELETE" }),
  chat: (user: string, message: string, newConversation = false) =>
    call<ChatReply>(`/api/chat`, {
      method: "POST",
      body: JSON.stringify({ user, message, new_conversation: newConversation }),
    }),
  stats: () => call<Stats>(`/api/stats`),
  evalReports: () => call<{ reports: Report[] }>(`/api/eval`),
};
