/** Sieve's logo: a flat version of the 3D hero ring, three thin orange strands crossing
 *  in an ellipse (the rim of a sieve). Static in the header; it turns while something
 *  loads (`spinning`) and draws itself in the first-visit intro (`draw`). CSS in globals.css. */
export function RingMark({ size = 24, spinning = false, draw = false, className = "" }: {
  size?: number;
  spinning?: boolean;
  draw?: boolean;
  className?: string;
}) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" fill="none"
      className={`${spinning ? "mark-spin" : ""} ${draw ? "mark-draw" : ""} ${className}`}>
      <g className="mark-strands" strokeLinecap="round">
        {/* pathLength=1 lets the intro draw each strand with one dash */}
        <ellipse cx="12" cy="12" rx="10" ry="4.2" transform="rotate(-14 12 12)" stroke="#ff6b2c" strokeWidth="1.6" pathLength={1} />
        <ellipse cx="12" cy="12" rx="10" ry="4.2" transform="rotate(2 12 12)" stroke="#ff9466" strokeWidth="1.2" pathLength={1} />
        <ellipse cx="12" cy="12" rx="10" ry="4.2" transform="rotate(18 12 12)" stroke="#c94a17" strokeWidth="1.2" pathLength={1} />
      </g>
    </svg>
  );
}

/** Loading indicator: the turning mark plus words (for screen readers and everyone else). */
export function RingLoader({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-small text-muted">
      <RingMark size={20} spinning />
      <span>{label}…</span>
    </span>
  );
}
