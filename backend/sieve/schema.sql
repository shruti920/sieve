-- Sieve database schema.
-- Safe to run many times: every statement is "if not exists", so this file
-- doubles as a tiny migration system for a project this size.

create extension if not exists vector;   -- pgvector: embeddings + similarity search

-- One row per company job board we pull from.
create table if not exists companies (
    id              bigint generated always as identity primary key,
    slug            text not null,
    ats             text not null check (ats in ('greenhouse', 'lever', 'ashby')),
    last_fetched_at timestamptz,
    last_status     text,           -- 'ok' or an error message
    unique (ats, slug)
);
-- Migrations added after the first version (each is safe to re-run):
alter table companies add column if not exists name text;   -- display name, e.g. "Newton School"
-- false = removed from companies.yaml; its jobs get closed so they don't stay "open" forever
alter table companies add column if not exists active boolean not null default true;
alter table companies drop constraint if exists companies_ats_check;
alter table companies add constraint companies_ats_check
    check (ats in ('greenhouse', 'lever', 'ashby', 'smartrecruiters'));

-- One row per job posting, ever seen. We never delete: closed jobs get closed_at.
create table if not exists jobs (
    id              bigint generated always as identity primary key,
    company_id      bigint not null references companies(id),
    external_id     text not null,          -- the ATS's own id for this posting
    title           text not null,
    url             text,
    location_raw    text,                   -- exactly what the ATS says, unparsed
    department      text,
    employment_type text,                   -- e.g. FullTime, Intern (when the ATS gives it)
    workplace_type  text,                   -- e.g. remote / hybrid / onsite (when given)
    description     text not null default '',
    raw             jsonb not null,         -- the full original record, for later re-parsing
    content_hash    text not null,          -- sha256 of the fields we care about
    first_seen_at   timestamptz not null default now(),
    last_seen_at    timestamptz not null default now(),
    content_changed_at timestamptz not null default now(),
    closed_at       timestamptz,            -- null = still open
    unique (company_id, external_id),

    -- Full-text search vector, kept up to date by Postgres itself.
    -- Title words weigh more (A) than description words (B).
    search tsvector generated always as (
        setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(description, '')), 'B')
    ) stored
);

create index if not exists jobs_search_idx on jobs using gin (search);
create index if not exists jobs_open_idx on jobs (company_id) where closed_at is null;

-- Facts derived from each job (rules today; the LLM fills in unclear ones later).
-- Kept in a separate table from `jobs` because they're *our opinion* about the
-- posting, and they get recomputed when the rules change. `jobs` holds only
-- what the company actually published.
create table if not exists job_facts (
    job_id          bigint primary key references jobs(id),
    content_hash    text not null,      -- the job version these facts were computed from
    rules_version   int not null,
    source          text not null,      -- 'rules' or 'llm'
    work_mode       text not null,
    employment_type text not null,
    seniority       text not null,
    min_years       int,
    india_cities    text[] not null default '{}',
    india_eligible  boolean,            -- null = unclear
    level_fit       boolean,
    in_pool         boolean,            -- true = target pool, false = set aside, null = unclear
    evidence        jsonb not null,     -- why: {"location": "...", "level": "...", "years": "..."}
    computed_at     timestamptz not null default now()
);
create index if not exists job_facts_pool_idx on job_facts (in_pool);

-- One embedding per job (only jobs in or possibly in the target pool).
-- Separate table so a different model = a clean recompute, and so the big
-- vectors don't slow down ordinary queries on `jobs`.
create table if not exists job_embeddings (
    job_id       bigint primary key references jobs(id),
    content_hash text not null,         -- job version this embedding was made from
    model        text not null,         -- e.g. BAAI/bge-small-en-v1.5
    card         text not null,         -- the exact text that was embedded
    embedding    vector(384) not null,
    created_at   timestamptz not null default now()
);
-- No vector index (HNSW) yet: with a few hundred rows an exact scan takes
-- about a millisecond and is 100% accurate. See JOURNAL Day 2 for when to add one.

-- One row per ingestion run, so we can show how the job market changes day to day.
create table if not exists ingest_runs (
    id             bigint generated always as identity primary key,
    started_at     timestamptz not null default now(),
    finished_at    timestamptz,
    boards_ok      int default 0,
    boards_failed  int default 0,
    jobs_seen      int default 0,
    jobs_new       int default 0,
    jobs_changed   int default 0,
    jobs_unchanged int default 0,
    jobs_closed    int default 0,
    jobs_reopened  int default 0
);

-- Every LLM answer, keyed by a hash of (messages, schema): the same question is
-- never paid for twice, and a changed prompt or job text is simply a new key.
create table if not exists llm_cache (
    key        text primary key,
    task       text not null,            -- 'extract', 'rerank', ...
    provider   text not null,
    model      text not null,
    value      jsonb not null,           -- the validated answer
    usage      jsonb not null default '{}',
    seconds    real,
    created_at timestamptz not null default now()
);

-- Stage 2b: what the LLM read out of a posting (level, location, eligibility,
-- internship dates), each with a quote, and which quotes we found in the text.
-- job_facts merges these in; a quote we can't find is not trusted.
create table if not exists job_details (
    job_id         bigint primary key references jobs(id),
    content_hash   text not null,        -- job version this was read from
    prompt_version int not null,
    provider       text not null,
    model          text not null,
    data           jsonb not null,
    verified       jsonb not null,       -- {"level": true, "india": false, ...}
    created_at     timestamptz not null default now()
);

-- The agent (agent.py). A user, their resume (optional), and their long-term memory:
-- preferences they stated, each with the words they said it in.
create table if not exists users (
    id         text primary key,
    resume     text,                      -- sent to the LLM only by judge_fit
    created_at timestamptz not null default now()
);
create table if not exists user_prefs (
    id         bigint generated always as identity primary key,
    user_id    text not null references users(id),
    kind       text not null check (kind in ('level', 'city', 'exclude_word', 'exclude_company', 'like')),
    value      text not null,
    said       text not null,             -- the user's own words this came from (checked)
    active     boolean not null default true,  -- forget = false, kept for the record
    created_at timestamptz not null default now()
);
-- One row per agent turn: what was asked, every tool call, the answer. For debugging and evals.
create table if not exists agent_traces (
    id           bigint generated always as identity primary key,
    user_id      text not null,
    user_message text not null,
    answer       text not null,
    steps        jsonb not null,          -- [{"tool": ..., "args": ..., "ok": ..., "ms": ...}, ...]
    models       text[] not null,
    invented_ids bigint[] not null default '{}',  -- job ids the answer cited that no tool returned
    seconds      real,
    created_at   timestamptz not null default now()
);
