# KO/PEP through the full pipeline, past a gate that said no

**The 15:30 gate failed on both conditions** — ADF p 0.2108 against a required 0.05, half-life 380 days against a required 252 — **and this was run anyway, at the user's direction.** The 15:45 amendment records the override. What it tests is my own gate: I asserted a spread with those numbers is not tradeable, and this checks whether that assertion was right.

**Not a hunt for a pair that works.** INTC/AMD remains the study. Anything here was obtained past a closed gate by someone who had already seen the diagnostic.

| pair             | period        |   sharpe_net |   sharpe_gross |    cagr |   total_return |   max_dd |   n_trades |   ann_turnover |
|:-----------------|:--------------|-------------:|---------------:|--------:|---------------:|---------:|-----------:|---------------:|
| KO/PEP (control) | in-sample     |       0.6901 |         0.7541 |  0.0549 |         5.4307 |  -0.1993 |        184 |        10.5658 |
| KO/PEP (control) | out-of-sample |      -0.4263 |        -0.3509 | -0.024  |        -0.2486 |  -0.2798 |         48 |         8.0878 |

INTC/AMD for comparison: in-sample +0.1402, out-of-sample -0.0175.

Deflated Sharpe against KO/PEP's own 18 trials: 0.0005.

## The prediction written at 15:45

| Claim | Outcome |
|---|---|
| in-sample above +0.1402 | HELD (+0.6901) |
| out-of-sample below +0.5 | HELD (-0.4263) |

**The gate's logic holds.** A 380-day half-life is not harvestable by a 60-to-250-day z-score: the signal enters and exits several times inside a single reversion, and costs take what is left. Refusing to backtest on that basis was the right call, and overriding it confirmed the call rather than overturning it.

## All eighteen, in-sample

|   entry |   exit |   window |   sharpe_net |   cagr |   max_dd |   n_trades |   time_in_mkt |   ann_turnover |
|--------:|-------:|---------:|-------------:|-------:|---------:|-----------:|--------------:|---------------:|
|     2   |    0.5 |       60 |       0.6901 | 0.0549 |  -0.1993 |        184 |        0.4218 |        10.5658 |
|     1.5 |    0.5 |       60 |       0.609  | 0.0536 |  -0.1961 |        254 |        0.5175 |        14.5854 |
|     2.5 |    0.5 |       60 |       0.586  | 0.0388 |  -0.183  |        117 |        0.3017 |         6.7185 |
|     1.5 |    0   |       60 |       0.5786 | 0.0548 |  -0.1961 |        207 |        0.6463 |        11.8865 |
|     2   |    0   |       60 |       0.5749 | 0.0497 |  -0.1961 |        158 |        0.5567 |         9.0728 |
|     2.5 |    0   |       60 |       0.4939 | 0.0364 |  -0.2335 |        107 |        0.4138 |         6.1442 |
|     2   |    0.5 |      120 |       0.4817 | 0.0371 |  -0.2144 |        109 |        0.4339 |         6.2591 |
|     1.5 |    0.5 |      120 |       0.4269 | 0.0351 |  -0.2253 |        148 |        0.5342 |         8.4986 |
|     2   |    0   |      120 |       0.4225 | 0.0353 |  -0.2144 |         93 |        0.5633 |         5.3116 |
|     2.5 |    0   |      120 |       0.405  | 0.0298 |  -0.2025 |         67 |        0.4394 |         3.8186 |
|     1.5 |    0   |      120 |       0.4004 | 0.0352 |  -0.2144 |        114 |        0.6525 |         6.5175 |
|     1.5 |    0.5 |      250 |       0.391  | 0.0327 |  -0.2144 |         89 |        0.5685 |         5.0819 |
|     2.5 |    0.5 |      120 |       0.3321 | 0.0213 |  -0.2639 |         69 |        0.3326 |         3.9622 |
|     2   |    0.5 |      250 |       0.2977 | 0.0219 |  -0.1984 |         56 |        0.4733 |         3.187  |
|     2.5 |    0.5 |      250 |       0.297  | 0.0204 |  -0.1984 |         41 |        0.3948 |         2.3256 |
|     2   |    0   |      250 |       0.2852 | 0.0232 |  -0.2088 |         48 |        0.6185 |         2.7276 |
|     1.5 |    0   |      250 |       0.2764 | 0.0235 |  -0.2426 |         63 |        0.7196 |         3.5889 |
|     2.5 |    0   |      250 |       0.2512 | 0.0187 |  -0.2387 |         36 |        0.5281 |         2.0385 |

## Trial accounting

These 18 are KO/PEP's own and are logged under `IS_KOPEP`. The INTC/AMD Deflated Sharpe still discounts **18**, not 36: a different pair is a different hypothesis, and nothing here could have been selected as the INTC/AMD result, which was frozen at 10:17:50. The control has its own lock, its own freeze (`is_freeze_kopep`) and its own unlock (`oos_unlock_kopep`), so the study's access count stays at three.
