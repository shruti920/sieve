"use client";

import { useState } from "react";

/* A company's real logo, from the best source that answers:
 *
 *   1. Brandfetch (when NEXT_PUBLIC_BRANDFETCH_CLIENT_ID is set): crisp brand icons. Its
 *      images must be hotlinked from an <img>, never fetched by a server or re-hosted.
 *      `fallback/404` makes a brand it doesn't know fail, so we can fall through.
 *   2. Google's public favicon service: no key, good for most companies. For a site it
 *      doesn't know it still answers, with a 16px globe, so a tiny image counts as a miss.
 *   3. A letter tile in a colour picked from the name, so it is the same on every visit.
 *
 * Logos identify whose job it is; they are shown as-is, never recoloured or edited. */

const BRANDFETCH_ID = process.env.NEXT_PUBLIC_BRANDFETCH_CLIENT_ID;

function sources(domain: string, px: number): string[] {
  const d = encodeURIComponent(domain);
  const size = Math.min(256, Math.max(32, px * 2)); // 2x for sharp edges on high-density screens
  const out: string[] = [];
  if (BRANDFETCH_ID)
    out.push(`https://cdn.brandfetch.io/domain/${d}/w/${size}/h/${size}/fallback/404/icon?c=${BRANDFETCH_ID}`);
  out.push(`https://www.google.com/s2/favicons?domain=${d}&sz=128`);
  return out;
}

// muted tile colours that sit well on the dark surfaces
const TILE = ["#3b2a1f", "#1f2f3b", "#2a1f3b", "#1f3b2c", "#3b1f2a", "#33331f", "#1f363b"];

export function CompanyLogo({ name, domain, size = 40, className = "" }: {
  name: string;
  domain?: string | null;
  size?: number;
  className?: string;
}) {
  const list = domain ? sources(domain, size) : [];
  const [i, setI] = useState(0);
  const src = list[i];
  const radius = Math.round(size * 0.24);
  const box = `relative grid shrink-0 place-items-center overflow-hidden ${className}`;

  if (!src) {
    let h = 0;
    for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return (
      <span aria-hidden className={`${box} font-semibold text-ink/90 ring-1 ring-inset ring-white/10`}
        style={{ width: size, height: size, borderRadius: radius, background: TILE[h % TILE.length], fontSize: size * 0.42 }}>
        {name.trim().charAt(0).toUpperCase() || "?"}
      </span>
    );
  }

  return (
    // white plate: most logos are drawn for light backgrounds
    <span aria-hidden className={`${box} bg-white ring-1 ring-inset ring-black/5`}
      style={{ width: size, height: size, borderRadius: radius }}>
      {/* eslint-disable-next-line @next/next/no-img-element -- third-party logo CDNs require a plain hotlinked <img> */}
      <img key={src} src={src} alt="" width={size} height={size} loading="lazy" decoding="async"
        referrerPolicy="strict-origin-when-cross-origin"
        className={src.includes("google.com") ? "h-[70%] w-[70%] object-contain" : "h-full w-full object-cover"}
        onError={() => setI((n) => n + 1)}
        onLoad={(e) => { if (e.currentTarget.naturalWidth < 32) setI((n) => n + 1); }} />
    </span>
  );
}
