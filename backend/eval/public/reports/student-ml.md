# Eval report: persona `student-ml`

Generated 2026-11-29 20:29 UTC. 73 labelled jobs, 4 worth showing (0 good fit). 0 labelled jobs have closed since.

> ⚠️ 73 of 73 labels are drafts not yet checked by a human.
> ⚠️ The LLM rerank is scored against draft labels written by an LLM (Claude): treat its numbers as provisional until a human checks the labels.

Rerank: verdicts {'fit': 2, 'stretch': 1, 'not_a_fit': 17}, 82% of reasons grounded in exact quotes, models gemini-3.5-flash-lite, openai/gpt-oss-120b.

| system | P@5 | nDCG@10 | R@10 | judged@10 |
|---|---|---|---|---|
| keyword/query | 0.00 | 0.00 | 0.00 | 1.00 |
| vector/query | 0.20 | 0.36 | 0.50 | 1.00 |
| hybrid/query | 0.20 | 0.29 | 0.50 | 1.00 |
| keyword/resume | 0.00 | 0.14 | 0.25 | 1.00 |
| vector/resume | 0.20 | 0.20 | 0.25 | 1.00 |
| hybrid/resume | 0.20 | 0.20 | 0.25 | 1.00 |
| keyword/query+filter | 0.40 | 0.44 | 0.50 | 1.00 |
| vector/query+filter | 0.40 | 0.65 | 0.75 | 1.00 |
| hybrid/query+filter | 0.40 | 0.41 | 0.50 | 1.00 |
| keyword/resume+filter | 0.40 | 0.54 | 0.50 | 1.00 |
| vector/resume+filter | 0.40 | 0.81 | 1.00 | 1.00 |
| hybrid/resume+filter | 0.40 | 0.66 | 0.75 | 1.00 |
| keyword/query+lenient | 0.00 | 0.12 | 0.25 | 1.00 |
| vector/query+lenient | 0.20 | 0.52 | 0.50 | 1.00 |
| hybrid/query+lenient | 0.20 | 0.33 | 0.50 | 1.00 |
| rerank(vector/query+filter) | 0.60 | 0.75 | 0.75 | 1.00 |
