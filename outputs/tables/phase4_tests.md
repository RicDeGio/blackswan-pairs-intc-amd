# Phase 4: short interest against the spread

24 fortnightly settlements for both legs, 2025-10-15 to 2026-09-30 - the full rolling window the free Nasdaq source holds. Hedge ratio unchanged from the in-sample estimate (0.693889).

Four tests, declared before computing them. Bonferroni threshold p < 0.0125.

| test                                                   | asks                                                                |   n |   pearson_r |   p_value |   spearman_r |   spearman_p | sig_raw   | sig_bonferroni   |
|:-------------------------------------------------------|:--------------------------------------------------------------------|----:|------------:|----------:|-------------:|-------------:|:----------|:-----------------|
| 1. rel SI change vs same-fortnight spread change       | does relative positioning move with the spread, contemporaneously?  |  23 |      0.4537 |    0.0297 |       0.4773 |       0.0213 | True      | False            |
| 2. rel SI change vs NEXT fortnight, publication-lagged | could you have traded it? uses the publication date, not settlement |  22 |      0.263  |    0.237  |       0.1733 |       0.4404 | False     | False            |
| 3. rel SI level vs spread z-score level                | is heavier relative shorting seen when the spread is stretched?     |  24 |      0.3442 |    0.0995 |       0.3478 |       0.0958 | False     | False            |
| 4. combined SI change vs absolute spread move          | does crowding coincide with bigger dislocations?                    |  23 |      0.223  |    0.3064 |       0.2391 |       0.2718 | False     | False            |

**Power.** At n=24 the smallest correlation reaching significance is |r| = 0.404, and 80% power needs a true |r| of roughly 0.55. This sample can only detect a very strong relationship.

**Result.** 1 of 4 clear raw p<0.05; 0 of 4 clear Bonferroni. A null here means nothing of that size is present, not that nothing is present.

**Publication lag.** Test 2 aligns on the publication date, roughly eight business days after settlement - more than half a fortnight. Treating settlement as the knowledge date would leak future information into a series this sparse.
