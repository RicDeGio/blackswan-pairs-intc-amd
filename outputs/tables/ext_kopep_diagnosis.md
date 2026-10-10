# Why KO/PEP collapsed out-of-sample

Same spread, same in-sample beta, two periods. Thresholds declared at 15:55 before computing.

|               |   adf_p |   half_life_days |   crossings_per_year |   spread_sd |   refit_beta |   refit_r2 |   years |   mean_hold |   n_spells |   local_half_life |   net_drift_sd_per_year |
|:--------------|--------:|-----------------:|---------------------:|------------:|-------------:|-----------:|--------:|------------:|-----------:|------------------:|------------------------:|
| in-sample     |  0.2108 |          379.915 |               3.2444 |      0.2543 |       1.017  |     0.9724 | 34.8294 |     20.1196 |        184 |           22.5048 |                 -0.0085 |
| out-of-sample |  0.9875 |          inf     |               6.6405 |      0.1338 |       0.9377 |     0.8116 | 11.746  |     30.0625 |         48 |           35.0959 |                  0.1412 |

## Verdict: Both effects are present and they are not the same size. The local reversion slowed by 56% (23 to 35 days on 250-day windows), which is real but modest. The long-run anchoring did not slow, it went away: the level drifted a net -0.009 sd per year in-sample and +0.141 out-of-sample, and whole-period ADF p moved from 0.21 to 0.99. The second dominates, and the magnitudes say why: over 11.7 years that drift carries the level 1.7 sd, comparable to the 2.0 sd entry threshold itself, so a strategy fading deviations is systematically short the direction the level is travelling. A 50% slower local clock does not turn +0.69 into -0.43; a level that walks past your entry band does.

| Hypothesis | Test | Value | Threshold | |
|---|---|---|---|---|
| (a) broke | ADF p | 0.9875 | > 0.5 | YES |
| (a) broke | refit R² | 0.8116 | < 0.8 | no |
| (a) broke | beta drift | 7.8% | > 30% | no |
| (b) slower | half-life | infd | > 760d | YES |

Median rolling half-life: **46 days before the split, 51 after** (1.1x).

The signal holds a position for **20 days** on average in-sample and **30 days** out-of-sample, against a half-life of 380 and inf days respectively.
