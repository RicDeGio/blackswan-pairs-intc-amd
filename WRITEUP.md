# INTC / AMD — writeup

**Riccardo De Giorgio** · BlackSwanQuants take-home, returning contributors track · 2026-10-10

## The result, in one line

There is no tradeable spread in this pair. All three conditions I set in advance for
calling a result real came back negative: the regression that was supposed to produce a
mean-reverting spread produced one indistinguishable from a random walk, and every later
phase is a different way of confirming that.

## Phases completed

All of Phases 1 to 5, including the out-of-sample run, plus three of the four optional
extensions: transaction costs with a rolling walk-forward, a Kalman filter for a
time-varying hedge ratio, and a second pair run as a method control.

Beyond the brief I added a fine-grained parameter sensitivity scan, because the grid I
had declared moved the thresholds in steps too coarse to answer the question the brief
actually asks — about *small* changes.

**How many things I tried: eighteen, and they were written down before any data was
loaded.** Entry, exit and lookback thresholds, three values by two by three. No others.
Every run in the project writes itself to `outputs/experiments.sqlite` as it happens, so
that count is a query a reviewer can run rather than a number I am asking anyone to take
on trust, and the deflated Sharpe discounts those eighteen rather than a convenient
subset. The later extensions — a second pair, a Kalman filter — are logged separately,
because a different pair is a different hypothesis and pooling them would inflate the
very count this is meant to make honest.

## Method choices, where there was one

**The pair.** INTC/AMD, fixed before looking at any data, on the only criterion available
that had nothing to do with performance: it is the one suggested pair where the Phase 4
short-interest source covers both legs. I verified that before committing, and ran no
spread diagnostic on any candidate beforehand — picking the pair whose spread looked best
would have been the first mistake available.

**Phase 3: the medium option**, a rolling hedge ratio with a rolling stationarity test,
rather than rolling correlation. Correlation between daily returns can stay high while
the relationship between the two *price levels* breaks down, and that is precisely this
pair's failure mode, so the simple option would have reported everything as healthy.

**Phase 5: the joint block bootstrap**, framed as a test of the null hypothesis rather
than as a robustness check. The alternative on the menu, an Ornstein-Uhlenbeck process
calibrated on the historical spread, assumes the mean reversion that is under test. The
bootstrap instead destroys the long-run relationship while preserving everything else, so
it answers the sharper question: what would this same procedure have produced if there
had been nothing to find?

**The extensions** were chosen to test claims this study had already made on weaker
evidence. The walk-forward refuted one of them outright, and the correction sits in the
script that made the claim. The second pair exists to separate "this pair is not
cointegrated" from "this pipeline would find nothing anywhere", a distinction the study
could not make on its own. I did not build the basket extension: widening a spread
presumes a two-asset spread worth widening, and there is none here.

## What I would do with more time

Phase 3 turned up one genuinely promising association, which I deliberately did not
exploit, because it was not pre-registered and I had already seen it. Pre-registering it
properly and testing it on a period nobody has looked at is the first thing I would do.

After that: the critical values behind the stationarity tests are optimistic, because the
hedge ratio was fitted on the same data whose residual is being tested, and the
Engle-Granger values are the correct ones. And every net figure here ignores the cost of
borrowing stock to short, so all of them flatter the strategy.

---

*Full detail, with every figure, in `FINDINGS.md`. Every decision, timestamped before the
matching computation, in `PREREGISTRATION.md`. How the AI assistant was used and where it
was wrong, in `AI_USAGE.md`. How to run any of it, in `README.md`.*
