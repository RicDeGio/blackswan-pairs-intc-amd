# Phase 5: the procedure against its own null

608 usable joint block-bootstrap paths of the in-sample returns (1000 drawn, 392 skipped for a non-positive fitted beta), 10-day blocks, seed 20261010.

| test               |   observed |   null_median |   null_sd |   null_p95 |   null_max |   p_value |   n_paths |
|:-------------------|-----------:|--------------:|----------:|-----------:|-----------:|----------:|----------:|
| A: frozen config   |     0.1402 |        0.1016 |    0.1678 |     0.3688 |     0.6925 |    0.4171 |       608 |
| B: whole procedure |     0.1402 |        0.2228 |    0.1484 |     0.4557 |     0.6925 |    0.7077 |       608 |

Pre-registered condition (3), bootstrap p < 0.05: **NOT MET** (Test B p = 0.7077).

Selecting the best of eighteen lifts the median null Sharpe from +0.1016 to +0.2228 on pure noise. That difference is the price of searching, and it is paid whether or not there is anything to find.
