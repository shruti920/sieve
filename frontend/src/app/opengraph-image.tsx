import { ImageResponse } from "next/og";

// The picture shown when a Sieve link is shared (LinkedIn, WhatsApp, X, Slack...). Built at
// build time from code, so it always matches the brand. Pages without their own use this one.

export const alt = "Sieve: an AI agent for jobs that actually fit you";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const STRANDS: [number, string, number][] = [[-14, "#ff6b2c", 1.6], [2, "#ff9466", 1.2], [18, "#c94a17", 1.2]];

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div style={{
        width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between",
        padding: "72px 80px", background: "#09090b", color: "#f2f2f3",
        backgroundImage: "radial-gradient(60% 80% at 50% -20%, rgba(255,107,44,0.35), rgba(255,107,44,0.05) 55%, transparent 80%)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <svg width="64" height="64" viewBox="0 0 24 24" fill="none">
            {STRANDS.map(([deg, color, w]) => (
              <ellipse key={deg} cx="12" cy="12" rx="10" ry="4.2" transform={`rotate(${deg} 12 12)`} stroke={color} strokeWidth={w} />
            ))}
          </svg>
          <span style={{ fontSize: 40, fontWeight: 700, letterSpacing: -1 }}>Sieve</span>
        </div>

        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ fontSize: 76, fontWeight: 700, lineHeight: 1.05, letterSpacing: -3, maxWidth: 940 }}>
            An AI agent for jobs that actually fit you.
          </div>
          <div style={{ marginTop: 28, fontSize: 30, color: "#a1a1aa", maxWidth: 900, lineHeight: 1.4 }}>
            Internships and entry-level jobs for freshers in India, from 112 company job boards, read daily.
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div style={{
            display: "flex", alignItems: "center", flex: 1, height: 76, borderRadius: 20, padding: "0 28px",
            border: "2px solid rgba(255,107,44,0.55)", background: "#111113", fontSize: 28, color: "#71717a",
          }}>
            Backend internship in Bengaluru, no sales roles
          </div>
          <div style={{
            display: "flex", alignItems: "center", height: 76, borderRadius: 20, padding: "0 32px",
            background: "#ff6b2c", color: "#0a0a0a", fontSize: 28, fontWeight: 700,
          }}>
            Ask Sieve →
          </div>
        </div>
      </div>
    ),
    size,
  );
}
