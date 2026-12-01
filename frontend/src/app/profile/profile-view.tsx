"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Spinner } from "@/components/ui";
import { api, type ApiError, type Me } from "@/lib/api";
import { resetUserId, useUserId } from "@/lib/user";

const KIND_TEXT: Record<string, string> = {
  exclude_word: "Never show titles containing",
  exclude_company: "Never show jobs at",
  city: "Only jobs in",
  level: "Only level",
  like: "Prefer (ranking only)",
};

export function ProfileView() {
  const user = useUserId();
  const [me, setMe] = useState<Me | null>(null);
  const [resume, setResume] = useState("");
  const [consent, setConsent] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    api.me(user)
      .then((m) => { setMe(m); setResume(m.resume ?? ""); setConsent(m.has_resume); })
      .catch((e: ApiError) => setError(e.message));
  }, [user, version]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true); setError(null); setStatus(null);
    try {
      await api.saveResume(user, resume, consent);
      setStatus("Saved. Use “Judge my fit” on any job.");
      setVersion((v) => v + 1);
    } catch (err) {
      setError((err as ApiError).message);
    } finally {
      setSaving(false);
    }
  }

  async function forget(id: number) {
    try { await api.forgetPref(user, id); setVersion((v) => v + 1); }
    catch (err) { setError((err as ApiError).message); }
  }

  async function deleteAll() {
    if (!window.confirm("Delete your resume, saved preferences and chat history from Sieve? This can't be undone.")) return;
    try {
      await api.deleteMe(user);
      resetUserId();
      window.location.reload();
    } catch (err) {
      setError((err as ApiError).message);
    }
  }

  if (!me && !error) return <div className="mt-8"><Spinner /></div>;

  return (
    <div className="mt-8 space-y-10">
      {error && <ErrorNote>{error}</ErrorNote>}

      <section>
        <h2 className="text-h3 font-semibold tracking-tight">Resume</h2>
        <p className="mt-1 text-sm text-muted">
          Paste it as plain text. It&rsquo;s used only when you ask how well you fit a job. Leave out your phone
          number and address: Sieve doesn&rsquo;t need them.
        </p>
        <form onSubmit={save} className="mt-3 space-y-3">
          <label htmlFor="resume" className="sr-only">Resume text</label>
          <textarea id="resume" value={resume} onChange={(e) => setResume(e.target.value)} rows={12}
            placeholder="Education, projects, internships, skills…"
            className="w-full rounded-lg border border-line bg-surface p-4 font-mono text-sm focus:border-line-strong focus:outline-none" />
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 accent-[var(--accent)]" />
            <span>
              I understand that when I ask &ldquo;how well do I fit?&rdquo;, my resume is sent to an AI provider (Google
              Gemini or Groq, free tier), which may use it to improve its products.
            </span>
          </label>
          <div className="flex items-center gap-3">
            <button disabled={saving || resume.trim().length < 50 || !consent}
              className="bg-accent rounded-md px-5 py-2.5 text-sm font-medium text-accent-ink hover:bg-accent-hover disabled:opacity-40">
              {saving ? "Saving…" : "Save resume"}
            </button>
            {resume.trim().length > 0 && resume.trim().length < 50 && (
              <span className="text-xs text-muted">At least 50 characters.</span>
            )}
            {status && <span role="status" className="text-sm text-fit">{status}</span>}
          </div>
        </form>
      </section>

      <section>
        <h2 className="text-h3 font-semibold tracking-tight">Saved preferences</h2>
        <p className="mt-1 text-sm text-muted">
          Things you told Sieve in chat. Dealbreakers are applied to every search, and each one keeps the words you used.
        </p>
        {me && me.prefs.length === 0 ? (
          <p className="mt-3 rounded-lg border border-dashed border-line p-4 text-sm text-muted">
            None yet. Try telling Sieve &ldquo;I never want sales roles&rdquo; on the Jobs page.
          </p>
        ) : (
          <ul className="mt-3 divide-y divide-line rounded-lg border border-line bg-surface">
            {me?.prefs.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
                <div>
                  <p>{KIND_TEXT[p.kind] ?? p.kind} <strong>{p.value}</strong></p>
                  <p className="text-xs text-muted">You said: &ldquo;{p.said}&rdquo;</p>
                </div>
                <button onClick={() => forget(p.id)} className="rounded-md px-2 py-1 text-muted hover:bg-surface-2 hover:text-ink">
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-lg border border-aside/30 p-4">
        <h2 className="text-h3 font-semibold tracking-tight">Delete my data</h2>
        <p className="mt-1 text-sm text-muted">Removes your resume, preferences and chat history from Sieve&rsquo;s database.</p>
        <button onClick={deleteAll} className="mt-3 rounded-lg border border-aside/50 px-3 py-1.5 text-sm text-aside hover:bg-aside-soft">
          Delete everything
        </button>
      </section>
    </div>
  );
}
