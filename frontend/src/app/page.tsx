import Link from "next/link";
import { DemoChat, EvalPanel, Funnel, HeroPrompt, LiveBadge, LogoMarquee, RevealOnScroll } from "./landing";

// One container for every section, so all left edges line up; 8-point spacing.
const CONTAINER = "mx-auto w-full max-w-6xl px-4 sm:px-6";

export default function Landing() {
  return (
    <>
      <RevealOnScroll />

      {/* ---------------------------------------------------------------- hero
          One job: show it's an AI agent you talk to, and let you ask right here. The prompt
          box is real: what you type is asked on the agent page. */}
      <section className="relative">
        <div aria-hidden className="dot-grid pointer-events-none absolute inset-0 -top-24" />
        <div className={`${CONTAINER} relative flex flex-col items-center pb-16 pt-16 text-center sm:pt-24 lg:pt-32`}>
          <div className="rise"><LiveBadge /></div>
          <h1 className="rise mt-7 max-w-[16ch] text-[2.5rem] font-semibold leading-[1.04] tracking-[-0.035em] sm:text-[3.25rem] lg:text-h1"
            style={{ animationDelay: "60ms" }}>
            An AI agent for jobs that actually fit you.
          </h1>
          <p className="rise mt-6 max-w-[56ch] text-body text-muted sm:text-lead" style={{ animationDelay: "120ms" }}>
            Tell it what you want in plain words. Sieve reads every open role at 112 companies each morning and shows
            interns and new grads in India the ones that fit, with the reason for every yes and every no.
          </p>
          <div className="rise mt-10 w-full max-w-2xl" style={{ animationDelay: "180ms" }}>
            <HeroPrompt />
          </div>
        </div>

        <div className="rise pb-8" style={{ animationDelay: "300ms" }}>
          <LogoMarquee />
        </div>
      </section>

      {/* ---------------------------------------------------------------- the agent, in action */}
      <section>
        <div className={`${CONTAINER} grid items-center gap-12 py-24 lg:grid-cols-12 lg:gap-16 lg:py-36`}>
          <div className="reveal lg:col-span-5">
            <p className="text-small font-medium text-accent">Watch it work</p>
            <h2 className="mt-3 text-[2rem] font-semibold leading-tight sm:text-h2">Tell it once. It remembers.</h2>
            <p className="mt-5 max-w-[44ch] text-body text-muted sm:text-lead">
              The agent searches, reads postings and judges your fit, and you see every step it took. Say a dealbreaker
              once and it applies to every search after, in your own words.
            </p>
            <Link href="/jobs" className="mt-8 inline-flex h-11 items-center rounded-xl border border-line-strong px-5 text-small font-medium text-ink transition-colors hover:border-faint">
              Try it yourself →
            </Link>
          </div>
          <div className="reveal min-w-0 lg:col-span-7">
            <DemoChat />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- how it decides */}
      <section id="how" className="scroll-mt-24">
        <div className={`${CONTAINER} py-24 lg:py-32`}>
          <p className="reveal text-small font-medium text-accent">How it decides</p>
          <h2 className="reveal mt-3 max-w-[22ch] text-[2rem] font-semibold leading-tight sm:text-h2">
            Three steps, and you can check every one.
          </h2>
          <ol className="mt-14 grid gap-4 md:grid-cols-3">
            <Step n="01" title="Read" delay={0}>
              Every morning Sieve reads the public job boards of 112 companies and compares them with yesterday: new,
              changed, closed.
            </Step>
            <Step n="02" title="Filter, with reasons" delay={100}>
              Rules, and an AI for the unclear cases, set aside senior roles, other countries and placeholder posts. Each
              decision keeps the line of the posting it came from.
            </Step>
            <Step n="03" title="Rank and explain" delay={200}>
              Your words are matched by meaning, your dealbreakers are hard filters, and on request an AI compares a job
              with your resume: fit, gaps, and what to check.
            </Step>
          </ol>
        </div>
      </section>

      {/* ---------------------------------------------------------------- funnel + evidence */}
      <section>
        <div className={`${CONTAINER} grid gap-16 py-24 lg:grid-cols-12 lg:gap-8 lg:py-32`}>
          <div className="min-w-0 lg:col-span-7">
            <p className="reveal text-small font-medium text-accent">The numbers, live</p>
            <h2 className="reveal mt-3 text-[2rem] font-semibold leading-tight sm:text-h2">From 12,000+ jobs to your ten.</h2>
            <div className="mt-12"><Funnel /></div>
          </div>
          <div className="reveal min-w-0 lg:col-span-4 lg:col-start-9 lg:self-end">
            <EvalPanel />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- last call */}
      <section>
        <div className={`${CONTAINER} py-24 text-center lg:py-32`}>
          <h2 className="reveal mx-auto max-w-[20ch] text-[2rem] font-semibold leading-tight sm:text-h2">
            What job are you looking for?
          </h2>
          <div className="reveal mx-auto mt-10 max-w-2xl"><HeroPrompt compact /></div>
        </div>
      </section>
    </>
  );
}

function Step({ n, title, delay, children }: { n: string; title: string; delay: number; children: React.ReactNode }) {
  return (
    <li className="reveal rounded-2xl border border-line bg-surface p-7" style={{ transitionDelay: `${delay}ms` }}>
      <p className="font-mono text-small text-accent">{n}</p>
      <h3 className="mt-6 text-h3 font-semibold">{title}</h3>
      <p className="mt-3 text-body text-muted">{children}</p>
    </li>
  );
}
