import Link from "next/link";
import { RingMark } from "@/components/ring-mark";
import { SieveRing3D } from "@/components/sieve-ring-3d";
import { CompanyGrid, DemoChat, EvalPanel, Funnel, HeroNumbers, RevealOnScroll } from "./landing";

// One container for every section, so all left edges line up; 8-point spacing.
const CONTAINER = "mx-auto w-full max-w-6xl px-4 sm:px-6";

export default function Landing() {
  return (
    <>
      <RevealOnScroll />

      {/* ---------------------------------------------------------------- hero
          Text in the left 5 of 12 columns, the ring (the page's one main element) in the
          right 7. On phones the ring comes first, smaller. */}
      <section className={`${CONTAINER} grid items-center gap-4 pb-16 pt-6 lg:min-h-[calc(100svh-4.75rem)] lg:grid-cols-12 lg:gap-8 lg:py-0`}>
        {/* No animation class on this wrapper: an animated element becomes its own layer, and
            the canvas's black would then cover the page's top gradient instead of blending. */}
        <div className="relative order-1 h-56 sm:h-80 lg:order-2 lg:col-span-7 lg:h-[32rem]">
          <SieveRing3D className="absolute inset-0"
            fallback={<div className="grid h-full place-items-center"><RingMark size={200} /></div>} />
        </div>

        <div className="order-2 min-w-0 lg:order-1 lg:col-span-5">
          <p className="rise text-small text-accent">~/sieve: job matching, explained</p>
          <h1 className="rise mt-4 text-[1.75rem] font-semibold leading-[1.15] sm:text-h1" style={{ animationDelay: "60ms" }}>
            Jobs that actually fit you.
          </h1>
          <p className="rise mt-5 max-w-[44ch] text-body text-muted sm:text-lead" style={{ animationDelay: "120ms" }}>
            Sieve reads every open role on 112 company job boards each day and keeps the few that fit interns and new
            graduates in India, with the reason for every yes and every no.
          </p>
          <div className="rise mt-8 flex flex-wrap items-center gap-x-6 gap-y-4" style={{ animationDelay: "180ms" }}>
            <Link href="/jobs"
              className="inline-flex h-12 items-center rounded-lg bg-accent px-6 text-body font-semibold text-accent-ink transition-colors hover:bg-accent-hover">
              Find my jobs →
            </Link>
            <a href="#how" className="text-body text-muted underline-offset-4 transition-colors hover:text-ink hover:underline">
              How it works
            </a>
          </div>
          <div className="rise mt-10" style={{ animationDelay: "240ms" }}>
            <HeroNumbers />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- the agent, in action */}
      <section className="border-t border-line">
        <div className={`${CONTAINER} grid gap-10 py-20 lg:grid-cols-12 lg:gap-8 lg:py-24`}>
          <div className="reveal lg:col-span-4">
            <h2 className="text-[1.5rem] font-semibold leading-tight sm:text-h2">Tell it once. It remembers.</h2>
            <p className="mt-4 max-w-[40ch] text-body text-muted">
              Ask in plain words. The agent searches, reads postings and judges your fit, and you can see every step it
              took. Say a dealbreaker once and it applies to every search after, in your own words.
            </p>
            <Link href="/jobs" className="mt-6 inline-block text-body text-ink underline underline-offset-4 hover:text-accent">
              Try it
            </Link>
          </div>
          <div className="reveal min-w-0 lg:col-span-8">
            <DemoChat />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- how it decides */}
      <section id="how" className="scroll-mt-24 border-t border-line">
        <div className={`${CONTAINER} py-20 lg:py-24`}>
          <h2 className="reveal max-w-[26ch] text-[1.5rem] font-semibold leading-tight sm:text-h2">
            Three steps, and you can check every one.
          </h2>
          <ol className="mt-10 grid gap-10 md:grid-cols-3 md:gap-8">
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
          <div className="reveal mt-16">
            <CompanyGrid />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- funnel + evidence */}
      <section className="border-t border-line">
        <div className={`${CONTAINER} grid gap-12 py-20 lg:grid-cols-12 lg:gap-8 lg:py-24`}>
          <div className="min-w-0 lg:col-span-7">
            <h2 className="reveal text-[1.5rem] font-semibold leading-tight sm:text-h2">From 12,648 jobs to your ten.</h2>
            <div className="mt-10"><Funnel /></div>
          </div>
          <div className="reveal min-w-0 lg:col-span-4 lg:col-start-9">
            <EvalPanel />
          </div>
        </div>
      </section>
    </>
  );
}

function Step({ n, title, delay, children }: { n: string; title: string; delay: number; children: React.ReactNode }) {
  return (
    <li className="reveal border-t border-line-strong pt-6" style={{ transitionDelay: `${delay}ms` }}>
      <p className="text-small text-accent">{n}</p>
      <h3 className="mt-2 text-h3 font-semibold">{title}</h3>
      <p className="mt-3 max-w-[40ch] text-body text-muted">{children}</p>
    </li>
  );
}
