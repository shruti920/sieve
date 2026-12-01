# Eval report: persona `bba-growth`

Generated 2026-11-29 20:30 UTC. 174 labelled jobs, 120 worth showing (26 good fit). 0 labelled jobs have closed since.

> ⚠️ 174 of 174 labels are drafts not yet checked by a human.
> ⚠️ The LLM rerank is scored against draft labels written by an LLM (Claude): treat its numbers as provisional until a human checks the labels.

Rerank: verdicts {'strong_fit': 1, 'fit': 7, 'stretch': 3, 'not_a_fit': 9}, 91% of reasons grounded in exact quotes, models gemini-3.5-flash-lite, openai/gpt-oss-120b.

| system | P@5 | nDCG@10 | R@10 | judged@10 |
|---|---|---|---|---|
| keyword/query | 0.80 | 0.67 | 0.07 | 1.00 |
| vector/query | 1.00 | 1.00 | 0.08 | 1.00 |
| hybrid/query | 1.00 | 0.84 | 0.08 | 1.00 |
| keyword/resume | 0.80 | 0.63 | 0.05 | 1.00 |
| vector/resume | 1.00 | 0.78 | 0.07 | 1.00 |
| hybrid/resume | 1.00 | 0.88 | 0.08 | 1.00 |
| keyword/query+filter | 1.00 | 0.63 | 0.07 | 1.00 |
| vector/query+filter | 1.00 | 0.96 | 0.08 | 1.00 |
| hybrid/query+filter | 1.00 | 0.81 | 0.08 | 1.00 |
| keyword/resume+filter | 0.60 | 0.66 | 0.06 | 1.00 |
| vector/resume+filter | 1.00 | 0.85 | 0.07 | 1.00 |
| hybrid/resume+filter | 1.00 | 0.91 | 0.08 | 1.00 |
| keyword/query+lenient | 0.80 | 0.67 | 0.07 | 1.00 |
| vector/query+lenient | 1.00 | 1.00 | 0.08 | 1.00 |
| hybrid/query+lenient | 1.00 | 0.84 | 0.08 | 1.00 |
| rerank(vector/query+filter) | 1.00 | 1.00 | 0.08 | 1.00 |
