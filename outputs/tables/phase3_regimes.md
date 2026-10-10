# Phase 3: stability and regime-conditional performance (in-sample)

Rolling window 500 days, step 10. Regimes are terciles of the rolling ADF p-value, declared in advance.

Rolling beta: min -0.447, median 0.347, max 1.004, negative in 17% of windows. Static beta 0.694.

Windows rejecting a unit root at 5%: 41 of 828.

| regime   |   days |   share |   mean_daily_bps |   ann_vol |   sharpe |   total_return |
|:---------|-------:|--------:|-----------------:|----------:|---------:|---------------:|
| strong   |   2760 |  0.3145 |           2.7804 |    0.179  |   0.3913 |         0.8085 |
| middle   |   2760 |  0.3145 |           2.3505 |    0.1993 |   0.2972 |         0.5385 |
| weak     |   2758 |  0.3142 |          -2.9819 |    0.1995 |  -0.3767 |        -0.6465 |

Strong minus weak Sharpe: +0.768.
