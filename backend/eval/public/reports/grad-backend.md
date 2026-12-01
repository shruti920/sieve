# Eval report: persona `grad-backend`

Generated 2026-11-29 20:26 UTC. 171 labelled jobs, 25 worth showing (3 good fit). 0 labelled jobs have closed since.

> ⚠️ 171 of 171 labels are drafts not yet checked by a human.
> ⚠️ The LLM rerank is scored against draft labels written by an LLM (Claude): treat its numbers as provisional until a human checks the labels.

Rerank: verdicts {'fit': 1, 'stretch': 6, 'not_a_fit': 13}, 95% of reasons grounded in exact quotes, models gemini-3.5-flash-lite, gemini-3.6-flash.

| system | P@5 | nDCG@10 | R@10 | judged@10 |
|---|---|---|---|---|
| keyword/query | 1.00 | 0.45 | 0.32 | 1.00 |
| vector/query | 0.60 | 0.58 | 0.24 | 1.00 |
| hybrid/query | 0.80 | 0.53 | 0.28 | 1.00 |
| keyword/resume | 0.60 | 0.18 | 0.12 | 1.00 |
| vector/resume | 0.60 | 0.57 | 0.24 | 1.00 |
| hybrid/resume | 0.60 | 0.26 | 0.16 | 1.00 |
| keyword/query+filter | 0.60 | 0.53 | 0.28 | 1.00 |
| vector/query+filter | 1.00 | 0.77 | 0.28 | 1.00 |
| hybrid/query+filter | 0.80 | 0.76 | 0.32 | 1.00 |
| keyword/resume+filter | 0.40 | 0.19 | 0.12 | 1.00 |
| vector/resume+filter | 0.80 | 0.63 | 0.24 | 1.00 |
| hybrid/resume+filter | 0.60 | 0.34 | 0.20 | 1.00 |
| keyword/query+lenient | 1.00 | 0.45 | 0.32 | 1.00 |
| vector/query+lenient | 0.80 | 0.74 | 0.32 | 1.00 |
| hybrid/query+lenient | 1.00 | 0.61 | 0.32 | 1.00 |
| rerank(vector/query+filter) | 1.00 | 0.92 | 0.36 | 1.00 |
