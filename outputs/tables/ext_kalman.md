# Extension: Kalman filter for a time-varying hedge ratio

delta = 1e-04, observation variance 2.783918 from the in-sample OLS residuals, initial state from the in-sample OLS fit. Everything else identical to the frozen configuration: entry 1.5, exit 0.5, 60-day z-score, 5 bps one-way, one-day lag. Beta estimation is the only variable.

Filtered beta ranges -0.300 to 1.198, median 0.534, and is **negative on 1% of days** against a static 0.694. Days with a non-positive beta are forced flat: there is no sensible way to hedge one leg with another that is moving against it.

| label                    |   is_sharpe |   oos_sharpe |   is_return |   oos_return |   ann_turnover |   n_trades |   time_in_mkt |   forced_flat_days |
|:-------------------------|------------:|-------------:|------------:|-------------:|---------------:|-----------:|--------------:|-------------------:|
| Kalman + 60d rolling z   |      0.0381 |       0.1902 |     -0.3205 |       0.2138 |        14.3331 |        332 |        0.5339 |                 27 |
| Kalman + own forecast sd |    nan      |     nan      |      0      |       0      |         0      |          0 |        0      |                  0 |

Static OLS for comparison: in-sample +0.1402, out-of-sample -0.0175, turnover 13.7x.

## The canonical formulation never trades

`e_t / sqrt(S_t)` opens no position at all. That is a result, not a bug: the observation variance inherited from the in-sample OLS residuals is 2.78, a direct consequence of R-squared 0.07, so the filter's own forecast variance says every deviation is inside expected noise and the z-score never reaches 1.5. The canonical version declines to trade a pair with no relationship, which is arguably the correct behaviour and is more than the rolling-window version manages.

## The prediction, scored part by part

| Claim | Outcome |
|---|---|
| in-sample below +0.1402 | HELD (+0.0381) |
| out-of-sample at or below zero | FAILED (+0.1902) |
| turnover above 13.7x | HELD (14.3x) |

**2 of 3 held, so the prediction did not hold.** The out-of-sample figure came in at +0.1902 rather than at or below zero. One standard error on a Sharpe over this period is about 0.29, so it is not distinguishable from zero - and the two samples disagree about the **sign** of the improvement, in-sample saying adapting beta hurts and out-of-sample saying it helps. Two samples disagreeing on sign is what noise looks like.

This is the third time the same question has been asked at a different frequency. The static fit never updates; the walk-forward updated annually and took the stitched Sharpe from +0.1402 to +0.0749; the Kalman filter updates daily. Adaptive hedging pays off when a real relationship drifts. When there is no relationship — which the KO/PEP control establishes is the case here — an adaptive beta chases noise and pays turnover for it.

No configuration is selected here, so the INTC/AMD Deflated Sharpe still discounts 18 trials. Runs are logged under `sample="KALMAN"`.
