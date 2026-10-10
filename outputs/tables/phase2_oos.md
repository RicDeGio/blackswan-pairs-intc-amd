# The out-of-sample run

One configuration, run once: entry 1.5, exit 0.5, window 60, 5 bps one-way, beta 0.693889 fitted on in-sample data and held fixed.

|              | in-sample            | out-of-sample         |
|:-------------|:---------------------|:----------------------|
| from         | 1980-03-17           | 2015-01-02            |
| to           | 2014-12-31           | 2026-10-09            |
| days         | 8777                 | 2960                  |
| sharpe_net   | 0.1402058048021014   | -0.017503868230539725 |
| sharpe_gross | 0.17610376406469783  | 0.010880752249879822  |
| cagr         | 0.008609661140626779 | -0.0254980688930031   |
| total_return | 0.3479507922763587   | -0.2616856902071939   |
| max_dd       | -0.7969868053969852  | -0.5776303067974105   |
| hit_rate     | 0.28540503588925603  | 0.3047297297297297    |
| n_trades     | 239                  | 69                    |
| time_in_mkt  | 0.5777600546883901   | 0.597972972972973     |
| ann_turnover | 13.695340093426006   | 11.918918918918923    |

Pre-registered condition (1), out-of-sample net Sharpe > 0.5: **NOT MET** (-0.0175).

Sharpe decay -0.1577. Deflated Sharpe against the 18 in-sample trials: 0.0278.
