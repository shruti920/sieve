# Sieve: Build Journal

This is the "why" behind every piece of Sieve. Read it top to bottom once, and before the
interview read the **"Questions you should be able to answer"** at the end of each day.
If you can answer those in your own words, you understand the project and it's genuinely yours.

---

## The big picture (read this first)

**What Sieve does, in one line:** every day it reads thousands of real job postings and, for each
person, returns a few jobs that fit, *each with a reason*, plus every rejected job *with the
rule that rejected it*. Then it **measures** how good those matches and reasons are.

**The pipeline we're building, stage by stage:**

```
 ┌─────────────┐   ┌──────────────┐   ┌──────────────┐   ┌────────────────┐   ┌──────────────┐
 │ 1. INGEST   │ → │ 2. EXTRACT   │ → │ 3. INDEX     │ → │ 4. MATCH       │ → │ 5. EVALUATE  │
 │ pull boards │   │ messy text → │   │ full-text +  │   │ filter → find  │   │ is it right? │
 │ daily, diff │   │ clean fields │   │ embeddings   │   │ → rank → explain│  │ numbers      │
 └─────────────┘   └──────────────┘   └──────────────┘   └────────────────┘   └──────────────┘
     Day 1 ✅          next              next              then                  then
                                                               ▲
                                              ┌────────────────┴───────┐
                                              │ AGENT: chat that learns │
                                              │ your preferences + uses │
                                              │ tools (search, explain) │
                                              └─────────────────────────┘
```

Each stage maps to a line in Elip's job description:

| Stage | Elip JD line |
|---|---|
| 1 Ingest | "semantic search over millions of **daily-changing** job postings" |
| 2 Extract | "hands-on LLM work (prompting, tool use, **structured outputs**)" |
| 3 Index | "semantic search", "retrieval" |
| 4 Match | "match people to jobs through **retrieval, ranking, and personalisation**" |
| Agent | "LLM-powered **agents that use tools and remember context**" |
| 5 Evaluate | "**evaluate and improve LLM output quality**" |

---

## The stack, and why each choice

| Piece | Choice | Why this | Why not the alternative |
|---|---|---|---|
| Backend language | **Python** | Every LLM, embedding and evaluation library is Python-first. Elip's JD is about LLMs and retrieval, where Python is the default. | Node/TS: you know it well, but the ML/eval ecosystem is thinner. We'll still use **Next.js for the UI**, your strength. |
| Package manager | **uv** | Fast, one tool for Python version + virtualenv + deps, with a lockfile (`uv.lock`) so anyone gets identical versions. | pip + venv: slower, no lockfile by default. |
| Database | **Postgres + pgvector** (Supabase in production) | One database does *everything*: normal tables, full-text search (BM25-like), **and** vector search. You already know Supabase from Quest to Crown. | A separate vector DB (Pinecone, Qdrant): another service to run, pay for and keep in sync. At our scale (≈11k jobs, and even ~1M), pgvector is plenty. |
| Local DB | **pgserver** (pip package) | Runs a real Postgres 16 + pgvector *from Python*, no Docker needed (your laptop has no Docker). Same SQL as Supabase. | Docker: not installed. SQLite: different SQL dialect, weaker full-text search, so we'd rewrite for production. |
| LLM | **Free tiers: Gemini + Groq** (decided with you) | ₹0. Both speak the OpenAI-compatible API format, so one code path can use either and fall back when one hits its limit. | Paid APIs: not possible right now. The constraint is actually useful (see "free-tier budget" below). |
| Embeddings | **Local open-source model** (next step) | Free, unlimited, runs on CPU, no rate limits. | API embeddings: spend scarce free quota on something a local model does well. |

---

## Day 1 (28 Nov): Ingestion ✅

### What we built
- `scripts/discover_boards.py`: tries ~230 company names on three job-board APIs and keeps the ones that work.
- `sieve/sources/__init__.py`: three small **adapters** that turn each ATS's JSON into one common `NormalizedJob` shape.
- `sieve/ingest.py`: the daily job. It downloads every board, **diffs** it against the database, and records a run summary.
- `sieve/schema.sql`: tables `companies`, `jobs`, `ingest_runs`, with a full-text search index.
- `tests/test_ingest.py`: 4 tests for the diff logic. All pass.

### Result (real numbers from the first run)
- **81 companies**, **11,408 open jobs**, downloaded in **~20 s**, stored in **~68 s**.
- Includes OpenAI, Anthropic, Stripe, Databricks, Paytm, Meesho, CRED, Groww, Zeta, Sarvam, Atlan, Supabase, PostHog, Linear.
- Second run right after: **11,408 unchanged, 0 changed, 0 new**. The diff is stable (no false "changes").

### Decision 1: where do the jobs come from?
Companies don't post jobs by hand on their websites. They use an **ATS (Applicant Tracking System)**
like Greenhouse, Lever or Ashby. These ATSs publish each company's open jobs as **public JSON**, *on purpose*,
so the company's careers page can display them. Example:
`https://api.lever.co/v0/postings/zeta?mode=json`

- **Why this:** legal, documented, structured, and real. These are the same kind of sources Elip uses. (Elip says its roles come from "companies hiring through Elip and public listings".)
- **Why not scrape LinkedIn/Naukri:** against their terms of service, they block bots, the HTML breaks often, and it's a bad thing to show a hiring company.
- **Why not a Kaggle dataset:** it's static. The whole point of Elip's problem is that jobs **change daily**, and a frozen CSV can't show that.

**How we found the companies:** we don't know which "slug" each company uses (`cred`? `cred-club`?), so
`discover_boards.py` simply *tries* every guess on all three APIs and keeps what answers. 90 boards answered;
we kept the 81 with at least one India/remote role.

### Decision 2: adapters → one common shape
Greenhouse, Lever and Ashby each return different JSON. Instead of `if ats == ...` checks spread
everywhere, each ATS gets a tiny function (`_greenhouse`, `_lever`, `_ashby`) that outputs the **same**
`NormalizedJob`. Everything after this point never needs to know where a job came from.
This is called the **adapter pattern**. Adding a 4th source (e.g. Workable) = one new function.

Quirks we handled (found by *looking at real responses first*, not guessing):
- **Greenhouse** HTML is *double-escaped* (`&lt;p&gt;` instead of `<p>`), so we unescape before parsing.
- **Lever** splits a posting into intro + `lists` (Responsibilities, **Requirements**) + closing text.
  If we only read `descriptionPlain`, we'd **lose the requirements**, the most important part for matching.
  So we stitch all parts together.
- **Ashby** has `isListed: false` for hidden jobs, which we skip.
- We keep the **full original record** in a `raw` JSON column. If we later want a field we ignored
  (e.g. Ashby compensation), we can re-parse without re-downloading.

### Decision 3: diff, don't rebuild
The naive approach: every day, delete all jobs and insert the fresh list. We don't do that.
For each job we compute a **content hash** (a fingerprint, SHA-256) of the fields we care about:
title, location, type, description. Then:

| Situation | What we do |
|---|---|
| never seen | insert → **new** |
| seen, hash differs | update → **changed** |
| seen, same hash | only update `last_seen_at` → **unchanged** |
| was closed, appears again | clear `closed_at` → **reopened** |
| open in DB, missing from the board | set `closed_at` → **closed** (never deleted) |

**Why this matters:** later stages are *expensive*. Embeddings take CPU time, and LLM extraction uses
scarce free quota. With diffing, a normal day only re-processes the few % of jobs that changed, not all 11,408.
This is exactly the "millions of **daily-changing** postings" problem from Elip's JD, and you can now
talk about it with real numbers.

**Why we hash content ourselves instead of using the ATS's `updated_at`:** boards bump `updated_at` for
reasons that don't change the job (internal edits, re-syncs). Trusting it would trigger useless re-work.
We also lowercase and normalise whitespace before hashing, so `"Python,  SQL"` and `"python, sql"` don't count as a change.
A test proves this.

**Why "close" instead of "delete":** history is data. We can later answer "how long do jobs stay open?"
or "which jobs closed since your last visit?", and a user's saved match never points to nothing.

### Decision 4: the safety rules (the part a senior engineer would check)
1. **If a board fails to download, we change nothing for that company.** Otherwise one network
   timeout would mark all of OpenAI's 876 jobs as "closed".
2. **If a board suddenly returns 0 jobs but we had ≥10 open, we refuse to close them.** It's far more
   likely the board moved or broke than that the company stopped hiring overnight. (Tested.)
3. **One database transaction per board**, so a crash halfway leaves other boards untouched.
4. **Politeness:** max 8 boards downloading at once, and an honest `User-Agent` saying what we are.

### What the data taught us (this decides the next steps)
I ran some quick quality checks. These findings are *why* the next stages exist. Use them in the interview:
- **Location is messy.** A naive `remote` filter happily returns "Remote - USA", which is useless to an
  Indian student. My first discovery regex even matched "**India**napolis" (fixed with word boundaries `\b`).
  → We need **structured extraction**: country, city, remote-allowed-from-where.
- **Employment type is missing for 7,668 / 11,408 jobs**, and "full-time" appears in 8 spellings
  (`FullTime`, `Full-time Employment`, `Full Time Employee`, `On-roll`...). → Normalise to one small set of values.
- **Keyword search has no sense of meaning.** Searching "llm retrieval engineer" ranks
  "Senior Analyst, Advanced Analytics" in the top 8, because it shares words, not meaning.
  → We need **embeddings** (meaning) **plus** keywords: **hybrid search**.
- **Descriptions average ~6,600 characters (~1,600 tokens).** Running an LLM over all 11,408 jobs ≈ **18 million
  tokens**. Free tiers give roughly 0.2–0.5M tokens or a few hundred requests per day. → We **cannot** LLM everything.
  This forces a smart design (next section).
- Only **172 of 11,408** postings are internships. → An open product question for you (see the end).

### The free-tier budget (turning a limitation into a design)
Because LLM calls are scarce, the plan is a **funnel**: cheap steps on everything, expensive steps on few.
```
11,408 jobs ──rules/regex (free, instant)──► ~2-4k relevant (India/remote, right seniority)
          ──embeddings (free, local)──────► top ~50 per person
          ──LLM rerank + explain (quota)──► top 5-10 per person, with reasons
```
Plus: **cache every LLM output by content hash**, so a job that hasn't changed is never sent to the LLM twice.
This is how real companies control LLM cost too. "I ran the whole system on free tiers by designing a funnel
and caching by content hash" is a strong interview story.

### Questions you should be able to answer (Day 1)
1. Where do Sieve's jobs come from, and why not scrape LinkedIn?
2. What is a content hash, and why don't we trust the ATS's `updated_at`?
3. Walk me through what happens to one job that changes its title tomorrow. And one that disappears.
4. Your laptop loses Wi-Fi halfway through ingestion. What happens to the data?
5. Why do we never delete jobs?
6. Why one Postgres instead of Postgres + Pinecone?
7. 11k jobs today. What breaks first at 5 million? (Hint: one-by-one `executemany` updates, loading all existing
   ids per company into memory, downloading everything every day. Answers: bulk `COPY` into a staging table and
   diff in SQL, incremental feeds where the ATS supports them, sharding boards across workers.)

---

## Day 2 (29 Nov): Rules, more sources, embeddings, hybrid search ✅

**Your decision today:** Sieve serves **interns + entry-level** (0–2 years) for people in India.

### What we built
- `sieve/rules.py`: the **rules layer**. Instant, free facts for every job (location eligibility, seniority,
  employment type, years required), each with **evidence** explaining why.
- `sieve/facts.py`: stores those facts in a `job_facts` table, incrementally.
- A 4th source, **SmartRecruiters** (Swiggy, Freshworks, Unacademy, Cars24, Whatfix...), plus ~250 more Indian company guesses.
- `sieve/sections.py`: cuts each posting down to its useful sections → a **job card**.
- `sieve/embed.py`: free local **embeddings** of each job card (`bge-small`, 384 numbers per job).
- `sieve/search.py`: **keyword**, **vector** and **hybrid** search, side by side.
- `python -m sieve daily`: the whole pipeline (ingest → facts → embed) in one command.
- Tests: **43 passing** (rules, sections, ingestion incl. retiring removed companies).

### Numbers
| | |
|---|---|
| Boards / open jobs | **112 / 12,626** (4 ATSs) |
| Decided by rules alone | **98.5%** of jobs (in pool or clearly not) |
| Target pool (rules) | **132** jobs (24 internships) |
| Unclear (→ LLM later) | **187** jobs (186 because the level is unclear, 11 because the location is) |
| Embedding speed (laptop CPU) | ~0.35 s/job → pool (319) in ~2 min; *all* 12.6k would be ~70 min |
| Quiet-day pipeline | ingest ~70 s, facts 1 s, embed 0.1 s |

### Decision 1: rules before the LLM (the funnel, stage 1)
We can't afford to send 12,626 jobs to a free-tier LLM. But most jobs are *obviously* out:
"Staff Engineer" or "Remote - USA" doesn't need AI to rule out. So simple rules (regular expressions)
handle the obvious cases, and **only the unclear ones (~1.5%) will go to the LLM**.

How each rule was designed: **look at real data first, then write the rule**. I listed the most common
location strings, title words and "N years" phrases across all jobs. That's how we learned:
- "Remote" mostly means *Remote - USA/Canada/UK*. Only 28 jobs say "Remote - India". So "remote" ≠ eligible.
- **"Manager" is ambiguous**: "Engineering Manager" or "Manager, Payments" are senior people-managers,
  but "Product Manager" is a role name and can be junior. So a comma or dash after "Manager" means senior;
  a plain "Product Manager" is left to the years requirement.
- **"Associate" is a trap**: "Associate Software Engineer" = entry, "Associate Director" = senior.
- **"N years"** appears in many contexts ("founded 12 years ago"), so it only counts if the word
  "experience" is within ~80 characters. When several appear ("5+ years backend, 2+ years Kubernetes"), we take
  the **largest minimum**, because that's the real bar.
- An "entry" title that still demands 3+ years is **not** entry-level. The years override the title.

**Three-valued logic:** every fact is `True`, `False` or `None` (*unclear*). That third value is the key
design idea. One clear "no" rules a job out, but a job only enters the pool if everything is a clear "yes".
Unclear → ask the LLM later. We never guess.

**Evidence = explainability.** Each fact stores *why*, e.g. `"level": "title contains 'Senior'"`,
`"years": "asks for 4+ years: '...4+ years running production database...'"`. This is the start of
"every no has a reason", Elip's core promise. We'll show it to users as *"Set aside: asks for 4+ years"*.

**Why rules and not just the LLM for everything?** Rules are free, instant, deterministic and testable
(we have 34 rule tests, each from a real title or location). LLMs are slow, rate-limited and sometimes wrong.
Use each where it's strongest. **Why not *only* rules?** Rules can't read "This role is open to candidates in
India" buried in paragraph 6, or judge if a plain "Software Engineer" is junior. That's what the LLM is for.

**Audit before trusting.** The first run put only 74 jobs in the pool, which looked suspicious, so I sampled the
rejected India-eligible jobs. The rejections were right ("4+ years running production databases",
"Principal Engineer"). The rules weren't too strict; **the sources were too US/senior-heavy**. Fix the
right thing: add more Indian companies, don't loosen correct rules.

### Decision 2: a 4th source (SmartRecruiters), and saying no to Workable
- Probed ~460 company names on 5 ATSs. SmartRecruiters added Swiggy (152 jobs), Freshworks, Unacademy, ixigo...
- SmartRecruiters needs **one request per job** to get the description (the list has none), so we only keep its
  boards if ≥25% of jobs are in India. Otherwise Grab's 448 jobs would cost 448 requests/day for 4 Indian roles.
- If *any* detail request fails, the whole board counts as failed, so a half-read board never "closes" jobs.
- **Workable** answered once, then started returning a bot-check page. **When a site signals it doesn't want
  automated access, we stop.** Being a good citizen of other people's APIs matters, especially for a company
  like Elip that depends on job data.
- **Names catch mistakes.** The slug `stage` turned out to be *KKR's* careers board, not the Indian OTT app.
  Instahyre is an aggregator with junk postings ("Talent killer"). Both are now excluded, with a comment saying why.
- **Bug found and fixed:** removing a company from the list left its jobs "open" forever (nobody fetched that
  board again). Now ingestion marks unlisted companies inactive and closes their jobs, but never if the
  list is empty (another safety rule). Tested.

**Honest finding for the interview:** even with 112 boards, **entry-level roles in India are rare on public
job boards** (~320 candidates out of 12,626). Most Indian internships flow through campus placement cells,
Internshala and referrals. That's a real insight about the market Elip works in. It also matches Elip's own
promise: *"A few relevant roles each morning. Some mornings, none."*

### Decision 3: embed a "job card", not the raw description
An **embedding** turns text into a list of numbers (a vector) so that texts with similar *meaning* get
nearby vectors. "ML engineer" and "machine learning engineer" land close together even with no shared words.

Model: **BAAI/bge-small-en-v1.5** via `fastembed`. It's free, runs on your CPU (no GPU, no API, no limits), and
has 384 dimensions. **Why not a bigger/better model?** It'd be slower on a laptop CPU, and for short job
texts the small one is strong. **Why not an API?** That would spend scarce free quota on something a local model does well.

**The catch:** this model reads at most **512 tokens** (~2,000 characters). Job descriptions average **~1,600 tokens**
and usually *start* with "About the company". Embed the raw text and you mostly embed the company's
marketing, the same for every job there. So `sections.py` splits postings at headings (282 of 322 had
recognisable ones), **keeps** role/responsibilities/qualifications, and **drops** "About us", benefits,
"Why join us" and equal-opportunity text. The result is a compact **job card**:
`"Backend Engineering Intern at Fampay (Engineering). Location: Bengaluru.\nAbout the role: ..."`.
The same card will later be sent to the LLM, so fewer tokens there too.

**BGE query prefix:** BGE was trained with queries starting with *"Represent this sentence for searching relevant
passages: "*. Documents don't get it; queries do. Skipping it quietly hurts results.
This is the kind of detail you only get by reading the model's docs. (Elip's JD: "picking up new tools from documentation".)

**Only the pool gets embedded** (in-pool + unclear = ~320 jobs, ~2 min). Embedding all 12.6k would take ~70 min
on this laptop for jobs no user will ever be shown. Incremental again: re-embed only if the content or the model changed.

**No vector index yet, on purpose.** pgvector can build an **HNSW** index (approximate nearest-neighbour search).
With ~300 vectors an exact scan takes about 1 ms and is 100% accurate, so an index would only add build time and
small recall loss. Add HNSW when rows reach roughly tens of thousands. (Interview answer: "at Elip's
millions-of-postings scale, HNSW with filtered search, tuned with `ef_search` for the recall/latency trade-off".)

### Decision 4: hybrid search with Reciprocal Rank Fusion
Three searches over the pool, compared on real queries:

| Query | Keyword | Vector | Lesson |
|---|---|---|---|
| `ML` | finds titles with literally "ML" | also finds "Machine Learning Engineer", "Data Scientist" | vectors understand abbreviations and synonyms |
| `backend internship python` | #1 is a vague "App dev" posting | #1 is Fampay's *Backend Engineering Intern* | keyword ranking rewards word counts, not fit |
| `someone who loves building user interfaces` | Customer Support, PM... (noise) | Frontend + Product Design roles | natural language needs meaning |

Keyword search still wins on **exact rare terms** (a specific framework, "Kafka", "Go"), where embeddings get fuzzy.
So **hybrid**: run both, then merge with **Reciprocal Rank Fusion**:

`score(job) = 1/(60 + rank_in_keyword) + 1/(60 + rank_in_vector)`

- It uses **ranks, not scores**. Keyword scores (0.0–0.1) and cosine similarities (0.6–0.9) are on different
  scales, so adding them directly would let one dominate. Ranks are comparable.
- A job high in *both* lists wins; a job in only one can still make it.
- k=60 is the standard constant from the original paper (Cormack et al., 2009). It stops the #1 spot from dominating.

One more fix: Postgres's `plainto_tsquery` **ANDs** words, so a long query ("backend intern python sql react")
needs *every* word in one job and returns nothing. We swap AND for **OR** and let ranking reward jobs matching more words.

**Honest status:** hybrid *looked* best on these 3 queries, but three queries and my eyes are not evidence.
That's exactly why the next big step is the **evaluation set**: labelled (person, job, relevant?) pairs, and
numbers like precision@5 for keyword vs vector vs hybrid vs hybrid+LLM-rerank.

### Questions you should be able to answer (Day 2)
1. Why rules first, LLM second? What does `None` mean for a fact, and why is it important?
2. Why is "Product Manager" not marked senior but "Manager, Payments" is?
3. A JD says "founded 20 years ago … 1+ years of experience in React … 4+ years of experience preferred". What does Sieve extract, and why?
4. The pool was only 74 jobs at first. How did you decide whether the rules or the data were the problem?
5. Why did you skip Workable? Why exclude Instahyre? What bug did removing a company reveal?
6. What is an embedding? Why embed a job card instead of the full description?
7. Why does the query get a prefix but documents don't?
8. Why no HNSW index? When would you add one, and what does it trade off?
9. Explain RRF. Why ranks instead of scores? What does k=60 do?
10. Why did keyword search return nothing for long queries at first, and how did you fix it?

---

## Day 3 (29 Nov): The evaluation harness, and the first real numbers ✅
Day 2 ended with "hybrid *looked* best, but my eyes are not evidence". Day 3 builds the thing that gives evidence.

### What we built
| Piece | File | What it does |
|---|---|---|
| Personas | `backend/eval/{public,private}/personas/*.yaml` | One person looking for a job: a typed query, a resume, dealbreakers, and a **relevance guide** |
| Pooling | `sieve eval pool PERSONA` | Runs every system, adds the union of their top 20 (plus every flagged internship) to a label file |
| Labelling | `sieve eval label PERSONA` | Shows one job at a time in the terminal; you answer 0 / 1 / 2 and a one-line reason |
| Scoring | `sieve eval run` | P@5, nDCG@10, R@10, judged@10 for 12 systems; writes a Markdown report |
| Level dealbreaker | `search.py` `level_filter` | A hard SQL filter: only jobs whose level is in the persona's list |

The first persona is real: **my own resume**, kept in `eval/private/` (git-ignored), with name and contact details removed.
A made-up persona in `eval/public/` shows the format to anyone who clones the repo.

### Decision 1: what does "relevant" mean? Write it down first
Grades given on different days, or by different people, only mean the same thing if the rule is written down
before labelling. So every persona has a `relevance_guide`:
**2 = good fit** (would apply), **1 = stretch** (worth showing, with a real gap), **0 = not for them**.
Three grades, not five: more levels make labels less consistent, and Elip itself shows three
(*strong fit / fit / stretch*).

Labelling taught us one rule we had not written: a posting can state **eligibility** ("2027 graduates of circuit
branches only"). A perfect skill match that the person isn't allowed to apply for is a 0. That's now in the guide.

### Decision 2: pooling (how to label without reading 12,000 jobs)
Borrowed from TREC, the big search-evaluation competitions: run every system, label the union of their top 20.
A job that no system ranks highly can't change any system's top-10 score, so it doesn't need a label.
Two additions keep this honest:
- Every job the rules flagged as an internship is also labelled, so we know **how many good jobs exist at all**
  (needed for recall).
- Unlabelled jobs count as "not relevant", and **judged@10** reports how often that assumption was used.
  When a new system (e.g. the LLM reranker) brings up unlabelled jobs, judged@10 drops and tells us to label more.

Labels are keyed by `ats:slug:external_id`, not our database row id, because row ids change when we move to
Supabase. Each label also stores the posting's content hash, so a label on a job that has since been edited shows up as **stale**.

### Decision 3: the metrics
- **P@5**: of the top 5, how many are worth showing (grade ≥ 1)? This is what a user sees first.
- **nDCG@10**: rewards putting the *best* jobs first. Gain is 2^grade − 1 (a good fit counts 3× a stretch),
  discounted by log₂(position + 1), divided by the best possible order, so 1.0 = perfect.
- **R@10**: of all known good jobs, how many made the top 10?
- **judged@10**: how much of the top 10 has a label (see above).

### The results (persona 1, 79 labelled jobs)
| system | P@5 | nDCG@10 | R@10 |
|---|---|---|---|
| keyword / typed query | 0.00 | 0.00 | 0.00 |
| vector / typed query | 0.20 | 0.18 | 0.50 |
| hybrid / typed query | 0.00 | 0.07 | 0.25 |
| hybrid / resume as query | 0.00 | 0.00 | 0.00 |
| **vector / typed query + level filter** | **0.60** | **0.55** | **1.00** |
| hybrid / typed query + level filter | 0.20 | 0.51 | 1.00 |
| keyword / typed query + level filter | 0.20 | 0.41 | 0.75 |

(All 12 systems are in the private report. judged@10 was 1.00 everywhere.)

**What it means:**
1. **Dealbreakers must be filters, not words in the query.** Without the filter, every system fills the top 10 with
   full-time AI and backend roles: "internship" is one word among 25, and the skill words win. Adding the level
   filter took vector search from P@5 0.20 to 0.60 and found all 4 relevant jobs. This is exactly how Elip
   describes its own product ("4 set aside: fintech").
2. **Hybrid was not "the safest" here.** I believed that on Day 2. With the filter on, hybrid ties vector on recall but
   loses on P@5, because the keyword list is noisy and RRF mixes that noise in. One persona can't settle it, but
   the belief is now a question.
3. **Resume-as-query is worse than a typed query.** A resume says what you *have done*, not what you *want*, and
   nothing in it says "internship". The rerank step should read the resume; the search step should use the wants.
4. **The remaining errors need facts the rules can't extract.** The top results with the filter are two
   Rubrik internships that match the stack perfectly but are only open to 2027 graduates of circuit branches,
   January to May. Graduation year, branch and dates are exactly what Stage 2b (LLM extraction) should pull out.
5. **Supply is the real problem.** Of ~12,600 open jobs, **1 is a good fit and 3 are stretches** for a pre-final-year
   student who wants a summer software internship in India. Most such internships are posted through campus
   placement cells and Internshala, not company job boards.

**Honest limits, said up front:**
- One persona, 4 relevant jobs: a single job moving changes P@5 by 0.20. These numbers show *direction*, not a
  precise score. More personas (made-up ones, and friends' resumes with consent) come next.
- The labels are **drafts written by Claude** following the guide, and are marked `by: claude-draft`. The report warns
  until a human has checked them (`sieve eval label shruti`). The LLM reranker must never be scored against labels
  written by the same kind of model without that check, or the evaluation would be grading itself.

### Questions you should be able to answer (Day 3)
1. How did you label the eval set? Who labelled it, and how do you know the labels are consistent?
2. What is pooling? What happens to a relevant job that no system retrieved?
3. Why P@5 *and* nDCG@10? What does nDCG reward that P@5 doesn't?
4. Why key labels by `ats:slug:external_id` and store the content hash?
5. With 4 relevant jobs, how much do you trust P@5 = 0.60? What would make you trust it more?
6. Why did the level filter help so much? Why are jobs with an *unknown* level left out by the filter?
7. Why is the resume a worse search query than the typed query, and where *should* the resume be used?
8. Why must LLM-drafted labels be checked by a human before they're used to score an LLM reranker?

---

## Day 3b (29 Nov): Six personas, a fairer level filter, and two rule bugs the eval found ✅
One persona with 4 relevant jobs can't tell systems apart. So: 5 more personas, made up (no real people's
data), chosen to be *different* from each other and from persona 1.

| Persona (`eval/public/personas/`) | Who | Levels | Labels | Worth showing | Good fit |
|---|---|---|---|---|---|
| `grad-backend` | 2026 CSE grad, Java/Spring + Python | entry | 152 | 27 | 3 |
| `grad-data` | 2025 statistics grad, SQL/Power BI | entry | 158 | 12 | 1 |
| `grad-devops` | 1 year cloud engineer, AWS/Terraform/k8s | entry | 154 | 19 | 1 |
| `student-ml` | 3rd-year CSE (AI/DS) student, PyTorch/NLP | intern | 65 | 4 | 0 |
| `bba-growth` | 2026 BBA grad, social media/marketing | intern + entry | 156 | 109 | 26 |
| persona 1 (private) | pre-final-year student, full-stack + AI | intern | 80 | 4 | 1 |

`bba-growth` is non-engineering on purpose: Sieve's users are interns and entry-level people in general, and it
turns out this is the group our sources serve best.

### Change 1: "entry level" needed a real definition
The first filter kept jobs whose seniority *word* was "entry". Only 4 jobs passed. But the rules also mark a
plain title ("Backend Developer") as fitting when it asks for at most 2 years. The filter now says:
- **intern**: the job is an internship
- **entry**: not an internship, and the rules decided its level fits (an entry title, or ≤ 2 years asked)

That's 24 internships and 108 entry-level jobs. The filter is built only from fixed SQL snippets. Unknown words raise
an error (there's a test), so no text from a persona file ever reaches the SQL.

### Change 2: pool every job at the persona's level
Pooling now adds every job that passes the persona's level filter, not only internships. So recall is exact for the
filtered systems: every job they *could* return has a label.

### Change 3: strict vs lenient filter, measured instead of argued
The strict filter leaves out jobs whose level is *unknown* (a plain "Software Engineer" with no years). That keeps
the promise "never a senior job", but it might hide good jobs. So a third variant, **lenient**, also keeps
unknown-level jobs. vector search, typed query:

| Persona | no filter | strict | lenient |
|---|---|---|---|
| persona 1 (intern) | 0.38 | **0.55** | 0.44 |
| student-ml (intern) | 0.36 | **0.65** | 0.52 |
| grad-backend | 0.58 | 0.73 | **0.77** |
| grad-data | 0.28 | **0.45** | 0.35 |
| grad-devops | **0.32** | 0.14 | **0.32** |
| bba-growth | **1.00** | 0.96 | **1.00** |

(nDCG@10. Average over the 6 personas: no filter 0.49, strict 0.58, lenient 0.57.)

**What it means:**
1. **Strict is right for internships.** "Intern" is almost always in the title, so the fact is reliable and the filter is precise.
2. **Strict breaks DevOps.** Every relevant DevOps job in our data has an *unknown* level (no level word, no years),
   and the jobs that *are* known entry-level are mostly sales roles (Swiggy alone has ~30 "Sales/Growth Manager I").
   So strict leaves only those.
3. **Neither variant wins everywhere, and the averages are a tie.** The real problem is the ~180 jobs with an
   unknown level. Resolving them is exactly Stage 2b (LLM extraction), and DevOps is the persona that will show
   whether it worked. Until then, strict stays the default: breaking the promise ("never a senior job") is worse than missing a stretch.

### Other findings
- **Vector beats keyword on nDCG for 4 of 6 personas.** The two exceptions are DevOps (keyword 0.69 vs vector 0.32) and
  data, whose queries are lists of exact tool names (Kubernetes, Terraform, AWS, SQL). That's the Day 2 prediction
  ("keyword wins on exact rare terms") showing up in numbers. Hybrid sits in between: best average P@5 without a filter
  (0.60), but it rarely puts the single best job first. With the filter, **vector / typed query is the best single
  setup on average** (P@5 0.60, nDCG@10 0.58), but no setup wins for every persona.
- **Resume as the query is worse almost everywhere.** It confirms the Day 3 finding with 6 personas instead of 1.
- **Supply is the biggest story.** For an ML internship there are **zero** good fits in ~12,600 jobs; for a data grad, one.
  For a marketing/ops graduate, 26. Public company job boards serve business roles and experienced engineers.
  Student engineering roles go through campus placements and Internshala.
- **R@10 means little for `bba-growth`**: with 109 relevant jobs, a perfect top 10 can only reach 0.09. That's why nDCG
  (normalised by the best possible top 10) is the headline metric.

### Two rule bugs the eval found (rules v2)
Reading 900 labels by hand surfaces things no unit test thought of:
- **"Intermediate Backend Engineer"** was treated as unknown level. "Intermediate" and "mid-level" now mean mid. GitLab's
  two Intermediate roles leave the pool.
- **Years in the title were ignored**: "Product Management – UPI Product | Experience : 6-9 yrs" was in a fresher's
  pool. The rules now read the title as well as the description.

Both have tests. `RULES_VERSION` went 1 → 2, so `facts` re-evaluated every job (31 s), and 6 more jobs were set aside.
(This is why some persona-1 numbers differ slightly from Day 3's table.)

**Same honesty as Day 3:** all ~770 labels are `claude-draft`. Every grade follows the persona's written guide, and
the reports warn until a human checks them. The 5 made-up personas' labels and reports are public
(`eval/public/`). The 6-persona summary that includes persona 1 is private.

### Questions you should be able to answer (Day 3b)
1. Why add made-up personas instead of only real ones? What can't they tell you?
2. Why did the "entry" filter first let only 4 jobs through, and what does "entry" mean now?
3. Strict or lenient: which did you choose, why, and what number would make you switch?
4. Why does strict filtering hurt the DevOps persona and help the internship personas?
5. Why is nDCG@10 the headline metric and not R@10?
6. Name two bugs the evaluation found that unit tests didn't. Why did fixing them need a `RULES_VERSION` bump?
7. How do you make sure text from a persona file can't inject SQL through the level filter?

---

## Day 4 (30 Nov): Free LLMs, verified extraction (Stage 2b) and the rerank (Stage 4) ✅
The keys are in, so this is the day the LLM joins the funnel. It has two jobs: read the postings the rules couldn't
decide (Stage 2b), and judge the top jobs against a person's resume (Stage 4). Both follow one rule from the first
line of this project: **every claim needs evidence**, and here the evidence is checked by code, not trusted.

### What we built
- `sieve/llm.py`: one function, `ask(task, system, user, PydanticModel)`, that returns a validated answer from the
  first free model that works. Handles retries, fallback, rate limits and caching.
- `sieve/extract.py` (Stage 2b): reads every pool job for level, location, eligibility (graduation years, degree)
  and internship dates, each with a quote; **checks every quote** against the posting.
- `facts.py` now merges those answers into `job_facts` (rules first, LLM only where the rules said "unclear").
- `sieve/rerank.py` (Stage 4): a verdict per job (strong fit / fit / stretch / not a fit) with reasons, gaps and
  "what to check", all tied to exact quotes from the resume and the posting.
- `eval run --rerank`: the rerank as a 16th system in the eval, plus its *grounding rate*.
- `copy-db`: one-time copy of the local database to Supabase (tested on a second local Postgres).
- Two new tables: `llm_cache` (every answer, keyed by a hash of the question) and `job_details` (Stage 2b answers).
- Tests: 85 (was 55). The LLM is faked in tests (`httpx.MockTransport`), so they need no key and no network.

### Decision 1: no SDK, one small function
Gemini and Groq both speak the **OpenAI chat API** ("OpenAI-compatible endpoints"), so a call is one HTTPS POST.
We send it with `httpx` (already a dependency) instead of adding the `openai` SDK or LangChain.
- *Why not LangChain?* It hides exactly the parts we need to control: what happens on a rate limit, which model
  answered, what gets cached. Our version is ~200 lines you can read top to bottom.
- *Why not the openai SDK?* It would work, but it adds a dependency for one POST, and its retry rules are its own.

**Structured output, two layers.** We build a JSON Schema from a Pydantic model and send it in "strict" mode. The model
is then constrained to that shape. Then we validate the reply with the same Pydantic model anyway, because free
models still sometimes wrap JSON in ``` fences or miss a field. A bad answer gets **one** retry with the validation
error shown to the model ("That answer was invalid: ... reply again"). Then we move on.

`strict_schema()` reshapes Pydantic's schema for strict mode: nested models are inlined (no `$ref`), every field is
required, no extra keys allowed. There's a test for each of those.

### Decision 2: which free model? Measured, not assumed
Same tiny question to each model, structured output on (30 Nov):

| Model | Answer time | Verdict |
|---|---|---|
| `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.5-flash` | 503 "high demand" or >45 s timeout | unusable on the free tier today |
| `gemini-2.5-flash` | 404 "no longer available to new users" | gone |
| `gemini-3.6-flash` | 5–21 s on real prompts | slow but careful |
| `gemini-3.5-flash-lite` | ~1.5 s | fast, generous limits |
| Groq `openai/gpt-oss-120b` | ~1–8 s | fast, but only 8,000 tokens/minute |

Then the three working ones judged the same 4 real jobs for the `grad-backend` persona. `gemini-3.6-flash` copied its
quotes exactly every time. `gpt-oss-120b` paraphrased half of its "quotes" (grounding 0.33–0.5). So:
- **extract** (many simple calls): `gemini-3.5-flash-lite`, then `gpt-oss-120b`
- **rerank** (fewer, harder calls): first `gemini-3.6-flash`, then `flash-lite`, then `gpt-oss-120b`. After the run, flash-lite
  moved to first: 3.6-flash's free quota lasted 5 calls (see Results).

**Fallback and cooldown.** A short rate limit (≤ 30 s) is waited out on the same model. A long one (daily quota gone)
puts *that model* on cooldown for the rest of the run and moves to the next. Per model, not per provider: we learned
that when Gemini rate-limited `flash-lite` (busy with the extraction) while `3.6-flash`, with its own quota, was
fine. A 400/401/404 is never retried: asking again won't fix a bad key.

**Cache.** The key is a SHA-256 of (messages + schema). Same job text + same prompt = free. Change the prompt or the
job is edited = new key, automatically. No "clear the cache" step to forget.

### Decision 3: every fact needs a quote, and code checks the quote
The prompt asks for each fact *and* the exact words that show it. `quote_found()` then looks for those words in the
posting (ignoring case, spacing and curly-vs-straight quotes; "..." may skip words if the pieces are in order).
**A fact whose quote isn't in the posting is treated as unclear, never as true.**

It paid off on the very first 5 jobs: for a job listed in ten cities, the model "quoted" *India - Remote / Mumbai, India /
Bangalore - Remote / Delhi, India*. But the real list has Singapore, Sydney and others in between. It had stitched
pieces together. The check rejected it. Small here, but it's exactly how a model invents a requirement.

Why this beats "ask a second LLM if the first one was right": string matching is exact, free and instant, and it can't
be talked into agreeing. (An LLM judge is still useful for things a quote can't prove, like "is this reason
*sensible*". That's a later step.)

### Decision 4: rules first, LLM second, in separate tables
The LLM **never overrides the rules**. It only fills in a fact the rules left as `None`. A "Senior" title stays senior
whatever the model says (there's a test).

Answers live in their own table, `job_details`, keyed by the job's content hash. `facts.py` computes the rules and then
merges the verified answers. Earlier, an LLM answer would have been *written into* `job_facts` and protected from
being overwritten. That has a trap: bumping `RULES_VERSION` would either wipe the LLM's answers or skip those jobs'
new rules. Now a rules bump recomputes everything and re-merges the stored answers for free.

### Decision 5: the judge must apply the product's own policy
First rerank test: all three models called "1–2 years of experience required" a **not a fit** for a fresher.
Sieve's level filter (and the labels) count ≤ 2 years as entry-level, because many such postings in India do hire
freshers. If the filter shows a job and the judge throws it away, the two halves of the product disagree. The
judge was sensible; it just didn't know our definition. So the prompt now says it explicitly: 1–2 years is a gap to
mention (fit or stretch), 3+ is not a fit. After that the verdicts matched the labels far better.

Lesson: a prompt is a spec. If a rule matters, write it down for the model, the same way the personas' relevance
guides write it down for the labeller.

Other rules in the rerank prompt, and why:
- **"Judge substance, not shared keywords"** ("React" ≠ "React Native"): the whole point of the rerank over retrieval.
- **Points written to "you"**, about work and skills: they're shown to the person; location and level were already filtered.
- **Fairness:** college, name, gender and background must not change the verdict. Writing it isn't proof. The planned
  fairness probe (same resume, only the name/college changed, compare verdicts) will measure it.
- **Pointwise** (one job per call): each answer is cached by (resume, job), so tomorrow only new jobs cost a call, and
  a long list can't push the resume out of the model's attention.

### Decision 6: whose data goes to the LLM
Job postings are public, so sending them to a provider is fine. **Resumes are personal.** Free tiers may use what you
send to improve their products. So:
- `eval run --rerank` skips private personas (your resume) unless you pass `--allow-private`. The public personas are made up.
- In the app, a real user must be told before their resume is sent to an LLM. That goes in the UI step.

### Results
**Stage 2b (extraction), 312 pool jobs, ~23 minutes, ₹0:**

| | before | after |
|---|---|---|
| Unclear jobs (rules couldn't decide) | 181 | **114** |
| Jobs decided (yes or no) | 98.6% | **99.1%** |
| In the pool | 131 | 150 |
| Decided by the LLM, with a verified quote | 0 | 70 (≈50 out: 3–10 years asked or wrong country; ≈20 in) |
| Level answers whose quote checked out | | 187 / 187 |
| Location answers whose quote checked out | | 306 / 307 (the one that failed is the stitched list) |
| Internships with eligibility read (grad years / degree) | | 113 verified, e.g. "Winter Intern: 2027 grads, Jan 2027, 5 months" |

Answered by `gemini-3.5-flash-lite` (248) and, when it was rate-limited, `gpt-oss-120b` (59). 2 failed, then
succeeded on the next run.

**Honest finding: the LLM can't resolve what the posting doesn't say.** 113 jobs still have no stated level, and the
model correctly answered "unclear" for them instead of guessing from the title. For DevOps that's most of the relevant
jobs, so the strict filter only rose from 0.14 to 0.21. The remaining fix is a product one: show these as
"level not stated" instead of hiding or promising them.

**Three bugs in my own first version, found by looking at the output:**
1. The quote check searched only the description. But the model also quoted the header lines we gave it
   ("Location: Bangalore, India", "Employment type: Intern"). Fix: check against exactly the text the model was shown.
   `reverify()` re-checked the stored answers with no new LLM calls.
2. "Graphic Designer, **2–5 years**" was set aside because the model called it "mid". But Sieve's policy is that
   the minimum years decide (2 ≤ 2 fits). The merge now follows the same rule as the rules layer. `RULES_VERSION` 2 → 3,
   because the merge is part of how facts are computed.
3. A posting literally says "810 years" (a lost dash). The merge now ignores years above 15, like the rules do.

**The LLM also audited my labels.** 16 draft labels had graded a job 1 ("level not stated") when the posting, further
down, asks for 3–8 years, or says "based in the United States". The guides say those are 0, so I corrected them, each
with the verified quote as the reason. Careful: correcting labels with the system's own output can make the system look
better than it is. I only did it where the guide's rule is mechanical (3+ years, wrong country) *and* the quote proves
it. A human should still check them. (This is also why some "before" numbers moved: e.g. DevOps without a filter
"lost" jobs that were never reachable.)

**Retrieval after Stage 2b** (6 personas, macro-averaged nDCG@10): strict filter **0.58 → 0.60**, lenient 0.57 → 0.56.
Strict now wins clearly, so it stays the default.

**Stage 4 (rerank), the 5 public personas, top 20 of `vector/query+filter`, 100 judgments:**

| Persona | P@5 before → after | nDCG@10 before → after | reasons grounded |
|---|---|---|---|
| grad-backend | 1.00 → 1.00 | 0.77 → **0.92** | 95% |
| grad-data | 0.60 → 0.60 | 0.45 → **0.63** | 93% |
| grad-devops | 0.20 → 0.40 | 0.21 → **0.29** | 74% |
| student-ml | 0.40 → 0.60 | 0.65 → **0.75** | 82% |
| bba-growth | 1.00 → 1.00 | 0.96 → **1.00** | 91% |
| **average** | 0.64 → **0.72** | 0.61 → **0.72** | |

The rerank helps every persona. It never makes a list worse. Example, `grad-backend`: the lending-fintech
"Backend Developer" (a good fit) moves from #3 to #1, with reasons quoting the resume ("Built REST APIs in Java Spring
Boot") and the posting ("Java/Java EE application development"), the gap ("requires at least 2 years"), and what to
check ("does Lendingkart consider graduating students?").

**Caveats, written into the reports too:**
- Labels are LLM drafts (mine) and the judge is an LLM. Two LLMs can share blind spots, so these numbers are
  provisional until a human checks the labels.
- The judgments came from a *mix* of models: `flash-lite` 81, `gpt-oss-120b` 14, `3.6-flash` 5. `3.6-flash` was the
  first choice but its free daily quota ran out after 5 calls. A primary that's usually out of quota just makes results
  harder to read, so **flash-lite is now first** for the rerank. DevOps' lower grounding (74%) comes from the
  `gpt-oss` judgments, which paraphrase.
- Your persona wasn't reranked (Decision 6).

### Supabase: what went wrong, and what was made safer
The `DATABASE_URL` in `.env` didn't connect:
1. The password was pasted *inside* the template's brackets: `...:[password]@...`. The brackets are part of
   Supabase's placeholder `[YOUR-PASSWORD]`, not of the URL.
2. Even without the brackets the server said "password authentication failed": so the password itself needs
   resetting (Project Settings → Database → Reset database password).
3. With SSL, the connection was reset before login. That's a network issue: some networks block or intercept TLS on
   port 5432. To be tested again once the password is fixed.

Worse, one error message **printed part of the password**: libpq misread the bracketed URL and quoted a piece of it as
the "host". Fix: `db.connect()` now catches connection errors and masks every 4+ character run that appears in the
password (`db.redact`, with a test that uses a fake password). Secrets must not reach logs, whatever the bug is.

Until Supabase works, run commands with `DATABASE_URL` empty (comment the line out in `.env`): everything then uses
the local database.

### Questions you should be able to answer (Day 4)
1. Why call the LLM with plain `httpx` instead of LangChain? What would you lose and gain?
2. Strict JSON Schema *and* Pydantic validation: why both?
3. What does the fallback do on a 429 with a 10 s wait, a 429 with a 1-hour wait, a 503, and a 401? Why differently?
4. Why is the cooldown per model and not per provider?
5. How does Sieve know an extracted fact isn't made up? What's one thing that check *can't* catch?
6. Why can't the LLM override a rules decision? Give an example where that matters.
7. Why are LLM answers in their own table instead of written straight into `job_facts`?
8. The judge called 1–2-year roles "not a fit". Was it wrong? What did you change, and why there?
9. Why pointwise reranking (one job per call) instead of sending all 20 jobs in one prompt?
10. Why isn't your resume sent to the LLM by the eval? What must the app do before sending a user's resume?
11. What is a grounding rate, and why is it a cheap test for hallucination?

---

## Day 5 (30 Nov): The agent: tools, memory, and an eval for it ✅
Until now Sieve was a pipeline: you give it a persona file, it gives you a ranked list. The agent makes it a
conversation. "I never want sales roles", "why don't I see Rubrik's senior jobs?", "which of these fits me best?".
It is built from the stages we already have, now exposed as **tools** the model can call.

### What we built
- `sieve/agent.py`: the tool-calling loop, six tools, the answer check, traces.
- `sieve/memory.py`: long-term memory, i.e. a user's saved preferences, enforced in SQL.
- `llm.chat()`: one step of a conversation with tools, with the same retries and fallback as `llm.ask()`
  (the retry code is now shared by both).
- `uv run python -m sieve chat`: talk to it in the terminal. `eval agent`: the agent eval.
- Three tables: `users`, `user_prefs`, `agent_traces`. Tests: 99 (was 85). The LLM is faked, so they need no key.

### Decision 1: what an "agent" is here, and why we wrote the loop ourselves
An agent is an LLM in a loop that can call functions: (1) send the conversation and the tool list, (2) if the model
asks for tools, run them and send back the results, (3) repeat until it answers in text. That's ~60 lines in
`respond()`. LangChain / LangGraph would hide the parts we care about most: the step limit, what happens when a
tool fails, and checking the answer. Same reasoning as Day 4.

**Step limit:** at most 6 tool rounds per message. Then one last call *with no tools offered*, so the model must answer
with what it has. Without the limit, a confused model can loop forever, and each loop costs free-tier quota.

**Which model?** We tested tool calling on all three free models first (`gemini-3.5-flash-lite`, Groq's `qwen3.8-27b`
and `gpt-oss-120b`): all three called the right tools, including two calls at once. Chain: flash-lite, then qwen, then gpt-oss.

### Decision 2: the six tools
| Tool | What it does | Built on |
|---|---|---|
| `search_jobs` | finds jobs; **the user's dealbreakers are applied automatically** | vector search + filter (the best system in the eval) |
| `job_details` | link, level evidence, eligibility, internship dates, but **only facts whose quote was verified** | Stage 2b |
| `judge_fit` | verdict, reasons, gaps, what to check, against the user's resume | Stage 4 rerank |
| `remember` / `forget` | save or remove a lasting preference | `memory.py` |
| `explain_set_aside` | "why don't I see X?": the rules' evidence, or which of *your* preferences hid it | Day 2's evidence |

Every tool's arguments are a Pydantic model (the same `strict_schema()` from Day 4 turns them into the tool
description). If the model sends bad arguments (`{"job_id": "abc"}`), the validation error goes back to it *as the
tool's result*, and it can fix the call. The turn doesn't crash. Same for "no job with id 99999999".

Results are kept short (8 jobs, one line each, 1,200-character summaries): every token of a tool result is re-sent
on each later step.

### Decision 3: memory in two layers
- **Short-term:** the conversation itself (last 6 user messages and everything after them). It's cut only *at a
  user message*, never between a tool call and its result: a tool result without its call is an invalid
  conversation and the API rejects it.
- **Long-term:** `user_prefs`, i.e. structured rows: `level`, `city`, `exclude_word`, `exclude_company` (hard filters)
  and `like` (soft: added to the search text, filters nothing).

Why structured rows and not "save this note": **the code enforces dealbreakers in SQL on every search.** The model can
add or remove a preference through a tool, but it can't skip one, misread it, or forget it 20 messages later. Proof
from the eval: after a *new session* (history gone), "Any jobs I could apply to?" still returns no sales roles.

**Every preference quotes the user.** `remember` must pass the user's own words in `said`, and `memory.add` checks those
words are in what the user wrote (Stage 2b's `quote_found()` again). So the agent can't save a preference the user
never stated. The app can show "you said: ..." next to every filter, so the user can see why a filter exists.

**Safety:** preference values come from a user's chat, so they're untrusted text going into SQL. Values travel only as
query parameters. Words are matched as whole words (`\msales\M`, so "Salesforce Developer" isn't hidden), with
every non-alphanumeric character escaped so `c++ (.*)` can't become regex syntax. There's a test with SQL-injection
and regex attempts.

### Decision 4: checking the answer: no invented jobs
The prompt says "cite every job as [job:ID]". The code then checks every cited id came back from a tool in this
conversation. An id that didn't is an **invented job**: it's removed from the answer ("[unverified job removed]")
and counted in the trace. In the eval runs: 0 invented ids. But the check is there for the day a model has a
bad day, and it costs nothing.

`explain_set_aside` reuses the real SQL filter, one preference at a time, to find which preference hid a job. A second
hand-written copy of the filter logic would one day disagree with the first.

### Decision 5: an eval for the agent
`eval/public/agent_scenarios.yaml`: 5 scripted conversations (8 turns), each turn with checks code can verify:
right tools called (and *not* called: "show me a couple more" must not save a preference), preference saved,
**every cited job respects the dealbreakers**, every cited job is in the user's city, and no invented jobs. That's
objective and repeatable. "It seemed fine when I tried it" isn't.

| Run | Checks passed | Invented jobs | Tool calls / turn |
|---|---|---|---|
| first | 13 / 18 (5 turns crashed, see below) | 0 | 4.3 |
| after the fixes | 100% | 0 | 2.4 |
| again (LLMs aren't deterministic) | 33 / 33 | 0 | 2.2 |

Made-up personas only: the conversation and resume go to the LLM provider.

### What the first runs taught us (four bugs, all mine)
1. **Location cut at 60 characters hid "India".** ClickHouse's location is "United States / Canada / ... / India". The
   tool cut it, and the model then told the user the job was "US/UK/AU". Now long lists keep the Indian or remote
   parts plus "(+5 more)". Lesson: whatever you trim from a tool result, the model can't know.
2. **"Why no senior jobs at Rubrik?" searched only "Rubrik"** and got its sales jobs, so the answer was misleading.
   Now the tool takes `company` and `title_words` separately, and reports how many matched and how many were set aside.
3. **Gemini's hidden "thought signature".** Gemini 3-generation models attach a signature to each tool call and
   reject the next step (HTTP 400) if it's missing. `chat()` rebuilt the tool calls and dropped it. Now every field is
   kept, and stripped only if the turn falls back to Groq, which may reject unknown fields.
4. **A wrong check, not a wrong agent.** The agent said "there's no job with ID 99999999", which is correct, but my
   regex didn't allow "no job". Fixed the check. An eval has bugs too: read every failure before believing it.

### Questions you should be able to answer (Day 5)
1. What makes something an "agent" and not a pipeline? Draw the loop.
2. Why is there a step limit, and what happens when it's reached?
3. Why are dealbreakers enforced in SQL instead of written in the prompt?
4. Short-term vs long-term memory: what's in each, and why is history cut only at user messages?
5. How does Sieve stop the agent from saving a preference the user never said?
6. A user types `c++ (.*)` as a word to exclude. Why doesn't that break or inject into the SQL?
7. What's an "invented job" and how is it caught?
8. Why does a bad tool argument go back to the model instead of raising an error?
9. What do the agent eval's checks measure, and what can't they measure?
10. Tell the story of one bug the agent eval found.

---

## Day 6 (30 Nov to 1 Dec): The web app, and designing it properly ✅
### What we built
- `backend/sieve/api.py` (FastAPI): a thin layer over code that already existed: search with your saved
  dealbreakers, job details, judge fit, profile (resume with a consent flag, preferences, delete my data), chat
  with the agent, stats and the eval reports. **No logic of its own**, so the web app can't drift from what the
  evals measured.
- `frontend/` (Next.js 16): landing page `/`, the app `/jobs` (search + agent chat + job details with "judge my
  fit"), `/profile`, `/eval`, `/about`. The browser only talks to Next; `/api/*` is forwarded to Python (one
  origin: no CORS, and the API address never reaches the browser).
- The 3D hero ring (`sieve-ring-3d.tsx`, Three.js) was built by a second session. This one wired it in.

### Decisions that matter for privacy and cost
- **No login yet.** The browser makes a random id and keeps it in localStorage. Nothing is stored that you
  didn't give, and the Profile page has "delete my data".
- **Resume only with consent.** It's saved only when you tick "my resume is sent to an AI provider", because
  judge-fit sends it to Gemini/Groq.
- **Chat history lives on the server**, not in the browser: a browser that sent its own history could forge
  tool results and slip invented jobs past the citation check.
- **AI endpoints are rate-limited** per user (40 an hour): free quotas are the scarcest resource.

### Design: rules instead of taste
The first two versions looked "AI-generated": glow blobs, particles, gradient text, a giant condensed title,
several buttons. The fix was to follow named design rules:
- **One main element per screen**: the turning ring. Everything else is quiet.
- **Rule of thirds + left alignment**: on desktop the text sits in the left 5 of 12 columns, the ring fills
  the right 7. Text is left-aligned (centred text gets hard to read after a few lines); every section uses the
  same max-width container, so all left edges line up (alignment).
- **Type scale**: one family (Geist; Geist Mono for numbers), a modular scale with ratio 1.25 from a 16px body:
  12 / 14 / 16 / 20 / 25 / 31 / 39 / 48. Headings 1.1 to 1.2 line height, body 1.6, paragraphs at most about
  65 characters wide (45 to 75 is the readable range).
- **8-point grid** for all spacing (8, 16, 24, 32, 48, 64, 96 px).
- **60/30/10 colour**: black, neutral greys, and one orange used only where action or emphasis is (the primary
  button, the current page dot, the ring, the best score).
- **Hick's law**: one primary button on the landing page; "How it works" is a quiet text link.
  **Fitts's law**: the main button is large (48px tall) and close to the text it follows.
  **Jakob's law**: a normal header: logo left, four links right, current page marked.
  **Miller's law**: four menu items, three steps, three numbers.
- **Motion, with restraint**: the ring turns; menu labels "decode" on hover (letters resolve left to right like
  generated tokens, 0.3 s); the logo (a flat ring mark) draws itself in a first-visit-only intro and turns while
  something loads. Everything stops for people whose device asks for reduced motion.

### Bugs found by using it
1. **The shared local database moved.** pgserver's Postgres stops when the last process using it exits and
   restarts on a *new port*, so the long-running API kept the old address. `db.connect()` now asks pgserver again
   and retries once, with a 15 s timeout so a request never hangs.
2. **Placeholder postings** ("test", "Blah Blah Blah") were in the pool. A rule now sets them aside, with a reason.
3. **Stale CSS.** Turbopack kept serving an old stylesheet after `globals.css` changed. Fix: stop the dev
   server, delete `frontend/.next/dev` and `.next/cache`, start it again.
4. **An API started without `DATABASE_URL` blanked** tried the broken Supabase URL. Health checks passed and
   every data call failed. Always start it through `.claude/launch.json`, which blanks it, until Supabase works.
5. **The decode effect could stay scrambled** if the tab lost focus mid-animation (browsers pause animation
   frames in background tabs). A timer now always restores the real word.

### The final UI pass (2 Dec)
- **A code font for the whole interface** (JetBrains Mono; chosen from comparisons of developer fonts for
  readability over long use). It makes Sieve look like the tool it is. Mono letters are wide (0.6em), so the
  scale is tighter: 12 / 13 / 15 / 18 / 22 / 28 / 40px. Long job-posting text stays in a plain sans (Geist),
  because paragraphs of mono get tiring.
- **Fewer pages**: landing, Jobs (with the agent) and Evaluation. "How it works" became a section of the
  landing page; Profile is reachable from the menu on wider screens and from the agent ("resume +").
- **The agent as a terminal you can watch**: each reply replays its *real* tool calls with timings
  (`→ search_jobs("backend internship") ✓ 3554 ms`), streams the answer, then shows the cited jobs as numbered
  cards matching `[1]`, `[2]` in the text. While it works, an honest elapsed-time counter, not a fake progress
  message. On phones the agent is the first tab.
- **The landing page shows the agent at work**: a scripted example session plays when it scrolls into view
  (its two jobs are real, open internships; it says it's an example).
- **Phone bugs found by measuring, not eyeballing**: at 300px the menu was 54px wider than the screen (the
  page zoomed out, as in the screenshot from a real phone), and a chat reply widened the page to 490px.
  The cause of the second: a CSS grid column grows to fit its widest content unless told not to
  (`grid-cols-1` = `minmax(0, 1fr)`, plus `min-w-0` on its children). Every page now has zero horizontal
  overflow at 300, 360 and 375px.

### Questions you should be able to answer (Day 6)
1. Why does the web app call a Python API instead of querying the database itself?
2. Why is chat history kept on the server and not sent by the browser?
3. What does "one origin" buy you, and how does the rewrite in `next.config.ts` give it?
4. Name four design laws you used and where each shows on the landing page.
5. Why left-aligned text and a 12-column grid instead of a centred hero?
6. What is a modular type scale, and what are Sieve's sizes?
7. How does the app avoid a flash of the intro for returning visitors?

---

## How to run it
```powershell
cd C:\dev\sieve\backend
uv sync                              # install exact dependency versions
uv run python -m sieve daily         # ingest -> facts -> extract -> embed (whole pipeline)
uv run python -m sieve extract --limit 5   # Stage 2b on a few jobs (needs a free LLM key)
uv run python -m sieve ingest        # just pull + diff all boards (≈1 min)
uv run python -m sieve facts         # just the rules layer
uv run python -m sieve embed         # just the embeddings (first time ≈2 min)
uv run python -m sieve search "backend internship python"   # keyword vs vector vs hybrid
uv run python -m sieve stats         # what's in the DB, last 5 runs
uv run python -m sieve eval pool shruti    # add every system's top jobs to the label file
uv run python -m sieve eval label shruti   # check / grade labels in the terminal (0/1/2)
uv run python -m sieve eval run            # score all systems, write eval/private/reports/
uv run python -m sieve eval run grad-backend grad-data grad-devops student-ml bba-growth --rerank
                                     # ... plus the LLM rerank, public personas only
uv run python -m sieve chat --user me -v               # talk to the agent (-v shows tool calls)
uv run python -m sieve chat --user me --resume my.txt  # ...with a resume, for "how well do I fit?"
uv run python -m sieve eval agent    # the agent eval (scripted conversations with checks)
uv run uvicorn sieve.api:app --port 8000   # the API for the web app (with DATABASE_URL blank for now)
cd ..\frontend; npm install; npm run dev -- --port 3001    # the web app, open http://localhost:3001
uv run python -m sieve copy-db       # once: copy the local database to Supabase (DATABASE_URL)
uv run pytest -q                     # run the tests
```
While `DATABASE_URL` is set but Supabase isn't working yet, put a `#` in front of that line in `.env`.
The local database lives in `backend/.pgdata` (git-ignored). Delete that folder to start fresh.

---

## Glossary
- **ATS**: Applicant Tracking System (Greenhouse, Lever, Ashby): the software companies use to post jobs and track applicants.
- **Slug**: a company's short id in a URL, e.g. `zeta` in `jobs.lever.co/zeta`.
- **Hash / SHA-256**: a fixed-length fingerprint of some text. Same text → same hash; any change → different hash.
- **Diff**: comparing new data with old to find what's new, changed, or gone.
- **Transaction**: a group of database changes that either all happen or none happen.
- **Full-text search (tsvector)**: Postgres's built-in keyword search with stemming ("engineers" matches "engineer") and ranking.
- **Embedding**: a list of numbers representing the *meaning* of text; similar meanings → nearby numbers.
- **Cosine similarity / distance**: how closely two vectors point in the same direction (1 = same meaning). pgvector's `<=>` is the distance (1 − similarity).
- **RRF (Reciprocal Rank Fusion)**: merging several ranked lists by summing 1/(k + rank).
- **HNSW**: a graph-based index for fast *approximate* nearest-neighbour search over many vectors.
- **Funnel**: cheap filters on everything, expensive steps only on the few that survive.
- **Three-valued logic**: true / false / unknown (`None`). "Unknown" is passed on to a smarter (costlier) step instead of guessed.
- **pgvector**: a Postgres extension that stores embeddings and finds the nearest ones fast.
- **Adapter pattern**: small converters that turn different input formats into one common format.
- **Persona**: one test person (query, resume, dealbreakers, relevance guide) used to evaluate matching.
- **Pooling**: labelling only the union of every system's top results, instead of every job.
- **P@k (precision at k)**: share of the top k results that are relevant.
- **nDCG@k**: a 0–1 score that rewards putting the most relevant results first.
- **Recall (R@k)**: share of all known relevant results that appear in the top k.
- **OpenAI-compatible API**: a provider accepting the same request format as OpenAI's chat API, so one client works for all.
- **Structured output / strict JSON Schema**: the model is constrained to reply in a given JSON shape.
- **Rate limit (HTTP 429)**: "too many requests, wait". **Cooldown**: skipping a model for a while after a long one.
- **Fallback chain**: an ordered list of models; the next is tried when one fails.
- **Grounding / grounded**: a claim backed by a quote that really appears in the source text.
- **Rerank**: re-ordering a short retrieved list with a slower, smarter judge. **Pointwise**: one item per call.
- **COPY**: Postgres's bulk import/export, much faster than row-by-row inserts.
- **Redaction**: masking secrets before text reaches a log or screen.
- **Agent**: an LLM in a loop that calls tools (functions) and reads their results until it can answer.
- **Tool / function calling**: the model replies with "call search_jobs with {query: ...}" instead of text.
- **Trace**: the record of one agent turn: every tool call, its arguments, result and time.
- **Short-term / long-term memory**: the current conversation / facts saved across conversations.
