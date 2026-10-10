# Phase 5: the procedure against its own null

**608 usable paths of 1000 drawn**, 10-day blocks, seed 20261010.

The 392 excluded paths are a finding, not bookkeeping. On 39% of synthetic paths carrying this pair's correlation and volatility clustering but no long-run relationship, the procedure cannot fit a positive hedge ratio and so never reaches a tradeable spread at all. The real data did clear that first hurdle, and clearing it carries no information, because 61% of pure noise clears it too. The null below is therefore conditional on getting that far, which is the same condition the real result satisfied.

| test               |   observed |   null_median |   null_sd |   null_p95 |   null_max |   p_value |   n_paths |
|:-------------------|-----------:|--------------:|----------:|-----------:|-----------:|----------:|----------:|
| A: frozen config   |     0.1402 |        0.1016 |    0.1678 |     0.3688 |     0.6925 |    0.4171 |       608 |
| B: whole procedure |     0.1402 |        0.2228 |    0.1484 |     0.4557 |     0.6925 |    0.7077 |       608 |

Pre-registered condition (3), bootstrap p < 0.05: **NOT MET** (Test B p = 0.7077).

Selecting the best of eighteen lifts the median null Sharpe from +0.1016 to +0.2228 on pure noise. That difference is the price of searching, and it is paid whether or not there is anything to find.
