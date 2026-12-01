"use client";

import { useEffect, useRef } from "react";
import { RingMark } from "./ring-mark";

const KEY = "sieve-intro-seen";
const SHOW_MS = 1500;
const FADE_MS = 500;

/** Runs in <head> before the first paint: marks a first visit so the intro shows without
 *  a flash, and returning visitors (or "reduce motion" users) never see it at all. */
export const INTRO_SCRIPT = `try{if(!localStorage.getItem('${KEY}')&&!matchMedia('(prefers-reduced-motion: reduce)').matches){document.documentElement.classList.add('intro')}}catch(e){}`;

/** First visit only: the ring mark draws itself, the name appears, then it fades away.
 *  The markup is always in the page; CSS shows it only when <html> has the "intro" class. */
export function Intro() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!document.documentElement.classList.contains("intro")) return;
    const t = window.setTimeout(finish, SHOW_MS);
    return () => window.clearTimeout(t);
  }, []);

  function finish() {
    const el = ref.current;
    if (!el || !document.documentElement.classList.contains("intro")) return;
    el.classList.add("leaving");
    try { localStorage.setItem(KEY, "1"); } catch {}
    window.setTimeout(() => document.documentElement.classList.remove("intro"), FADE_MS);
  }

  return (
    <div ref={ref} aria-hidden="true"
      className="intro-overlay fixed inset-0 z-[100] flex-col items-center justify-center gap-4 bg-black">
      <RingMark size={88} draw />
      <p className="rise text-h3 font-medium tracking-tight" style={{ animationDelay: "0.5s" }}>Sieve</p>
      <button onClick={finish} tabIndex={-1}
        className="absolute bottom-8 right-8 rounded-md px-3 py-2 text-small text-muted hover:text-ink">
        Skip
      </button>
    </div>
  );
}
