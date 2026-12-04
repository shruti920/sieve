"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

// Two quiet links and one primary action. Few choices (Hick), and it fits a 300px phone.
const LINKS = [
  { href: "/eval", label: "How it's measured", phone: false },
  { href: "/profile", label: "Profile", phone: false },
];

/** The current page is marked white with an orange dot (Jakob: what people expect). */
export function NavLinks() {
  const path = usePathname();
  const [play, setPlay] = useState<{ href: string; n: number } | null>(null);
  const trigger = (href: string) => setPlay((p) => ({ href, n: (p?.n ?? 0) + 1 }));
  return (
    <nav aria-label="Main" className="flex items-center gap-1">
      {LINKS.map((l) => {
        const active = path.startsWith(l.href);
        return (
          <Link key={l.href} href={l.href} aria-current={active ? "page" : undefined}
            onMouseEnter={() => trigger(l.href)} onFocus={() => trigger(l.href)}
            className={`relative whitespace-nowrap rounded-md px-2 py-2 text-small transition-colors sm:px-3 ${
              l.phone ? "" : "hidden sm:block"} ${active ? "text-ink" : "text-muted hover:text-ink"}`}>
            <DecodeText text={l.label} playKey={play?.href === l.href ? play.n : 0} />
            {active && <span aria-hidden className="absolute bottom-0.5 left-1/2 h-1 w-1 -translate-x-1/2 rounded-full bg-accent" />}
          </Link>
        );
      })}
      <Link href="/jobs" aria-current={path.startsWith("/jobs") ? "page" : undefined}
        onMouseEnter={() => trigger("/jobs")} onFocus={() => trigger("/jobs")}
        className="ml-1 whitespace-nowrap rounded-xl bg-accent px-3.5 py-2 text-small font-semibold text-accent-ink transition-colors hover:bg-accent-hover">
        <DecodeText text="Ask the agent" playKey={play?.href === "/jobs" ? play.n : 0} />
      </Link>
    </nav>
  );
}

const GLYPHS = "abcdefghijklmnopqrstuvwxyz0123456789<>/{}[]=+*#";
const DURATION_MS = 320;

/** On hover, the letters flicker through random characters and resolve left to right,
 *  like a model generating tokens. The real word stays in the DOM for screen readers
 *  (the animated copy is aria-hidden), and the width is fixed so nothing shifts. */
function DecodeText({ text, playKey }: { text: string; playKey: number }) {
  const [shown, setShown] = useState(text);
  const raf = useRef(0);

  // runs each time the parent bumps playKey (hover or keyboard focus on the link)
  useEffect(() => {
    if (!playKey || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / DURATION_MS);
      const settled = Math.floor(p * text.length);
      setShown(
        text
          .split("")
          .map((ch, i) => (i < settled || ch === " " ? ch : GLYPHS[Math.floor(Math.random() * GLYPHS.length)]))
          .join(""),
      );
      if (p < 1) raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
    // Animation frames pause in background tabs; never leave the word scrambled.
    const done = window.setTimeout(() => {
      cancelAnimationFrame(raf.current);
      setShown(text);
    }, DURATION_MS + 60);
    return () => {
      cancelAnimationFrame(raf.current);
      window.clearTimeout(done);
      setShown(text);
    };
  }, [playKey, text]);

  return (
    <span className="relative inline-block">
      <span className="invisible">{text}</span>
      <span aria-hidden className="absolute inset-0">{shown}</span>
      <span className="sr-only">{text}</span>
    </span>
  );
}
