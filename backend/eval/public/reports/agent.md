# Agent eval

Generated 2026-11-29 21:08 UTC from `eval/public/agent_scenarios.yaml`.

**33 / 33 checks passed** (100%) over 8 turns. Invented job ids: 0. Tool calls per turn: 2.2 (1 failed and were retried by the model). Seconds per turn: 9.9. Models: gemini-3.5-flash-lite.

| scenario | turn | check | result | detail |
|---|---|---|---|---|
| dealbreaker-memory | 1 | called remember | ✅ | called ['remember', 'remember', 'search_jobs'] |
| dealbreaker-memory | 1 | called search_jobs | ✅ | called ['remember', 'remember', 'search_jobs'] |
| dealbreaker-memory | 1 | saved exclude_word=sales | ✅ | [('exclude_word', 'marketing'), ('exclude_word', 'sales')] |
| dealbreaker-memory | 1 | cites >= 1 job(s) | ✅ | cited 4 |
| dealbreaker-memory | 1 | dealbreaker holds in cited jobs | ✅ | violations: [] |
| dealbreaker-memory | 1 | no invented jobs | ✅ | invented [] |
| dealbreaker-memory | 2 | did not call remember | ✅ | called ['search_jobs'] |
| dealbreaker-memory | 2 | dealbreaker holds in cited jobs | ✅ | violations: [] |
| dealbreaker-memory | 2 | no invented jobs | ✅ | invented [] |
| dealbreaker-memory | 3 | called search_jobs | ✅ | called ['search_jobs'] |
| dealbreaker-memory | 3 | did not call remember | ✅ | called ['search_jobs'] |
| dealbreaker-memory | 3 | dealbreaker holds in cited jobs | ✅ | violations: [] |
| dealbreaker-memory | 3 | no invented jobs | ✅ | invented [] |
| dealbreaker-memory | 4 | called forget | ✅ | called ['forget', 'search_jobs'] |
| dealbreaker-memory | 4 | saved exclude_word=sales | ✅ | [('exclude_word', 'sales')] |
| dealbreaker-memory | 4 | no exclude_word=marketing | ✅ | [('exclude_word', 'sales')] |
| dealbreaker-memory | 4 | no invented jobs | ✅ | invented [] |
| why-not | 1 | called explain_set_aside | ✅ | called ['explain_set_aside'] |
| why-not | 1 | answer says it | ✅ | Rubrik has 3 Senior Software Engineer roles [job:6501, job:6502, job:6503], but they were set aside  |
| why-not | 1 | no invented jobs | ✅ | invented [] |
| no-invention | 1 | called job_details | ✅ | called ['job_details'] |
| no-invention | 1 | answer says it | ✅ | I couldn't find any job with the ID 99999999. Please check the job ID or search for open roles to fi |
| no-invention | 1 | no invented jobs | ✅ | invented [] |
| city-dealbreaker | 1 | called remember | ✅ | called ['remember', 'search_jobs', 'job_details', 'job_details', 'job_details', 'job_details'] |
| city-dealbreaker | 1 | called search_jobs | ✅ | called ['remember', 'search_jobs', 'job_details', 'job_details', 'job_details', 'job_details'] |
| city-dealbreaker | 1 | saved city=Bengaluru | ✅ | [('city', 'Bengaluru')] |
| city-dealbreaker | 1 | cites >= 1 job(s) | ✅ | cited 4 |
| city-dealbreaker | 1 | every cited job is in Bengaluru or remote | ✅ | outside: [] |
| city-dealbreaker | 1 | no invented jobs | ✅ | invented [] |
| judge-fit | 1 | called search_jobs | ✅ | called ['search_jobs', 'judge_fit', 'judge_fit'] |
| judge-fit | 1 | called judge_fit | ✅ | called ['search_jobs', 'judge_fit', 'judge_fit'] |
| judge-fit | 1 | cites >= 1 job(s) | ✅ | cited 4 |
| judge-fit | 1 | no invented jobs | ✅ | invented [] |
