"use client";

import { use, useState } from "react";
import { browser } from "react-dom";

const KEY = "sieve-user";

/** The anonymous id this browser uses with Sieve. Made once, kept in localStorage.
 *  No login: whoever has the id is that user, so Sieve stores nothing you didn't give it. */
export function useUserId(): string {
  use(browser("Your anonymous Sieve id is kept in this browser's localStorage."));
  const [id] = useState(() => {
    try {
      const existing = localStorage.getItem(KEY);
      if (existing && /^[a-z0-9-]{8,64}$/.test(existing)) return existing;
      const fresh = crypto.randomUUID();
      localStorage.setItem(KEY, fresh);
      return fresh;
    } catch {
      return crypto.randomUUID(); // storage blocked: a fresh id for this visit only
    }
  });
  return id;
}

export function resetUserId(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {}
}
