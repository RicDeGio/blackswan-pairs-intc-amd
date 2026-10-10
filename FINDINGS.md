# Findings log — INTC / AMD pairs study

Running record of what was done and what it showed, written as the work happens.
This is the raw material the half-page writeup gets cut down from; it is not the
writeup itself.

Clock started 2026-10-10 09:00 CEST. Status below as of **10:35, 1h35 elapsed**.

---

## 1. State

| | |
|---|---|
| Phases complete | 1, 2a, 2b, 3 |
| Phases outstanding | OOS run, 4 (short interest), 5 (simulation), writeup |
| Declared trials used | **18 of 18** |
| Out-of-sample unlocks | **0** |
| Tests | 30 passing |
| `ruff check .` | clean |
| Commits | 11 |

Registry events, in order: `registry_reset` (10:17), `data_quality_scan` (10:17),
`is_freeze` (10:17). No `oos_unlock`.

---

## 2. What was built before any analysis

Decided in the first 45 minutes, before loading a price:

- **`PREREGISTRATION.md`** — pair, split date, the complete 18-configuration grid, the
  selection rule, and three conditions that would count as a positive result. Plus a
  written prediction that the main one would fail.
- **Code-level out-of-sample lock** — `pairs.out_of_sample()` raises
  `OutOfSampleLockedError` unless unlocked explicitly with a stated reason, and the
  unlock appends a timestamped row to a SQLite registry. Covered by 7 tests, including
  one asserting that test runs cannot write to the real registry.
- **Experiment registry** — every configuration logs itself as it runs, so `n_trials`
  for the Deflated Sharpe is a database query rather than a recollection.

The point of all three is that the honesty claims in the writeup are checkable by a
reader rather than asserted by the author.

---

## 3. Data

Full Yahoo history, **11,737 daily observations, 1980-03-17 to 2026-10-09**, no missing
days on either leg. Adjusted for splits and dividends: INTC paid a dividend for most of
the sample and AMD never has, so on unadjusted prices the hedge ratio would be absorbing
a cash flow rather than a price relationship.

The pre-registered 2015-01-01 split lands at **74.8% in-sample / 25.2% out-of-sample**,
and puts the 2017 Ryzen regime change inside the withheld period.

**Data quality: 21 mechanical checks, 0 outstanding flags.** Two first-pass flags were
investigated rather than waved through:

| Flag | Verdict |
|---|---|
| AMD 2002-10-03, price ratio 0.676 ≈ 2/3 | Not a split. An exact 3:2 is 0.6667, so this is 1.4% off, and the price kept falling (−3.3%, −8.8%) instead of stepping. It is the Q3 2002 profit warning. Detector tolerance tightened from 2% to 0.3%. |
| 45 days with both legs exactly flat | Real but harmless: 34 in the 1980s, 8 in the 1990s, 3 after 2000 — the signature of fractional pricing before 2001 decimalisation. Quantified: the smallest 1980s price step is 0.21% of the mean price against a 2.86% daily standard deviation, a ratio of 1:14. |

Cross-checked against a 597-ticker cache downloaded on a different day through a
different code path: 5,477 overlapping days, **maximum relative difference 0.000%**. The
only multi-week gap is 2001-09-10 → 2001-09-17, the week the exchanges were closed.

The audit reads the checkpoint file directly rather than going through the locked loader,
so it does not consume the out-of-sample unlock, and logs a separate `data_quality_scan`
event. It computes no spread, signal or performance statistic on the withheld period.

---

## 4. Phase 1 — the raw relationship

In-sample only, by choice: the brief invites a look at the drift "over the decades",
which would mean plotting the withheld period. Descriptive looking is not tuning, but it
is still looking, and abstaining costs nothing.

| Measure | Value |
|---|---|
| Daily return correlation, full in-sample | 0.478 |
| 120-day rolling correlation | −0.05 to 0.84, mean 0.46 |
| Price ratio INTC/AMD | 0.02 to 11.31 |
| Days with a move beyond ±40% | 0 |
| **Log-ratio crossings of its own mean** | **9 in 8,777 days** |
| **ADF on the naive β=1 log-ratio** | **p = 0.944** |

Correlation by decade: 0.557 / 0.330 / 0.545 / 0.491. The decade CAGRs diverge sharply
(1990s: INTC +43.6%, AMD +13.4%).

The naive ratio is a random walk. That is what justifies estimating a hedge ratio in
Phase 2 instead of assuming one — the regression has to earn its place.

---

## 5. Phase 2a — the spread is a random walk too

OLS on in-sample log prices: **β = 0.6939, α = −0.3040, R² = 0.0699**.

Verified independently: `corr(log INTC, log AMD) = 0.2645`, so R² = 0.0699, and
`cov/var` reproduces the same β.

| Test | Fitted spread | Naive β=1 spread |
|---|---|---|
| ADF p-value | **0.9449** | 0.9439 |
| Half-life | 14,277 days (57 years) | 12,290 days |
| Mean crossings | **5** in 8,777 days | 9 |

**The regression bought nothing.** p = 0.9449 against 0.9439.

Seven-year sub-periods, same fixed β — **0 of 5 reject a unit root**, and the spread's
mean marches in one direction throughout:

| Period | ADF p | Half-life (d) | Crossings | Spread mean |
|---|---|---|---|---|
| 1980–1987 | 0.337 | 97 | 38 | −2.76 |
| 1987–1994 | 0.278 | 184 | 23 | −1.49 |
| 1994–2001 | 0.406 | 453 | 13 | +0.41 |
| 2001–2008 | 0.642 | 294 | 19 | +0.76 |
| 2008–2014 | 0.957 | ∞ | 33 | +1.63 |

The cause is in the levels: across the in-sample window **INTC multiplies by 153 while
AMD loses 15%**. There is no stable level relationship to trade.

### The figure that matters most

`outputs/figures/phase2_spread.png`. The upper panel is a series that crosses its own
mean once in thirty-five years. The lower panel is its rolling z-score, oscillating in a
tidy ±4 band that looks exactly like a textbook entry signal.

> A rolling z-score of a random walk always looks tradeable, because the rolling mean
> chases the series. Anyone reading only the lower panel buys a signal that is not there.

---

## 6. Phase 2b — eighteen configurations, all logged

Entry {1.5, 2.0, 2.5} × exit {0.0, 0.5} × window {60, 120, 250}, 5 bps one-way, one-day
execution lag. Every run written to the registry as it happened.

| | |
|---|---|
| Best net Sharpe | **+0.140** |
| Median | **+0.028** |
| Worst | −0.068 |
| Positive | 13 of 18 |
| Max drawdown across the grid | −62% to −85% |

Selected by the pre-registered rule (highest in-sample net Sharpe):
**entry 1.5, exit 0.5, window 60** — Sharpe +0.140, **−79.7% drawdown**, **13.7× annual
turnover**, 239 trades, 58% of days in the market.

**PSR 0.796 → Deflated Sharpe 0.556.** The PSR looks respectable until it is discounted
for the eighteen attempts, at which point it is a coin flip. That gap is the single
clearest illustration in the project of why trial count has to be recorded.

### The one pattern in the grid is a tell, not a finding

Shorter windows score better, monotonically: the 60-day row is +0.13/+0.09/+0.12/+0.14/
+0.05/+0.06, the 250-day row is mostly negative. A 60-day rolling mean chases the spread
harder, so the z-score returns to zero more often **by construction**. The signal is
measuring its own window, not the pair. If there were real mean reversion the optimum
would sit near the half-life — which here is 57 years.

---

## 7. Phase 3 — the relationship never settled

Menu choice: **medium** (rolling hedge ratio + rolling ADF), not the simple
rolling-correlation option, because return correlation can stay high while the level
relationship breaks — this pair's actual failure mode.

500-day windows re-estimated every 10 days, 828 windows.

| | |
|---|---|
| Rolling β range | **−0.447 to +1.004**, sd 0.296 |
| Rolling β median | 0.347 — against a **static 0.694** |
| Windows with **negative** β | **17%** |
| Rolling R² | 0 to 0.95, median 0.441 |
| **Windows rejecting a unit root at 5%** | **41 of 828 = 5.0%** |

That last line is the cleanest number in the study: **a 5% rejection rate at a 5%
significance level is exactly what chance produces when the null is true everywhere.**
The spread is never stationary; the few rejections are false positives in the expected
quantity.

The static β the strategy trades sits near the top of the rolling range and is roughly
double the rolling median. For 17% of the sample the hedge was pointing the wrong way.

### A prediction that failed

Written at 10:25, before computing: *"the strong/weak regime gap will be small and not
clearly signed."*

| Regime | Days | Mean daily | Ann. vol | Sharpe |
|---|---|---|---|---|
| strong | 2,760 | +2.78 bps | 17.9% | **+0.391** |
| middle | 2,760 | +2.35 bps | 19.9% | +0.297 |
| weak | 2,758 | −2.98 bps | 20.0% | **−0.377** |

Gap **+0.768**. Large, clearly signed, prediction wrong.

Attacked from two directions before being believed:

- **Confounded with time?** No. Each decade is 26–42% strong, and the gap is positive in
  **4 of 4 decades**: +1.31, +0.47, +0.28, +1.59.
- **A handful of extreme days?** No. Trimming the top and bottom 1% *widens* it to
  **+1.037**.

Checked and not misread: the median daily return is 0.00 bps in both regimes, which is an
artefact of being flat 42% of the time, not evidence of anything.

**What this is:** an in-sample association, conditioned on a statistic computed in-sample.
The plausible mechanism is unremarkable — when the spread is actually mean-reverting, a
mean-reversion strategy makes money, and "mean-revertingness" persists long enough for a
two-year lookback to say something about the next two weeks.

**What this is not:** a strategy. A regime-filtered signal was not pre-registered, and
building one now that this table has been seen is precisely the move the exercise exists
to catch. It belongs in "what I would pre-register next", not in the results.

---

## 8. Signals for and against a real effect

### Against — the weight of the evidence

1. Fitted spread ADF p = 0.9449, indistinguishable from the naive β=1 spread's 0.9439.
2. Half-life 57 years; 5 mean crossings in 35 years.
3. 0 of 5 seven-year sub-periods stationary, with a monotonically drifting mean.
4. 41 of 828 rolling windows stationary at 5% — exactly the chance rate.
5. Rolling β from −0.45 to +1.00, negative 17% of the time; static β unrepresentative.
6. Full-sample level R² of 0.070.
7. Best of 18 configurations is Sharpe +0.140 with an 80% drawdown — in-sample, before
   any out-of-sample test.
8. Deflated Sharpe 0.556 — a coin flip once the 18 attempts are accounted for.
9. The grid's only structure (shorter window is better) is mechanical, not economic.

### For — what survives scrutiny

1. **Rolling R² reaches 0.95** on two-year windows, median 0.441, against 0.070 over the
   full sample. The legs genuinely do co-move over short horizons; what fails is the
   *long-run level* relationship. This is a textbook spurious-level-regression setup, and
   it means "no cointegration" is a sharper statement than "unrelated companies".
2. **The regime gap of +0.768**, positive in 4 of 4 decades and robust to trimming. Not
   nothing — but in-sample, conditioned in-sample, and not pre-registered.
3. **13 of 18 configurations positive** and median +0.028 — technically the right sign.
   See the honest reading below.
4. Daily return correlation 0.478 and sector logic both say these are related companies.
   The relationship is real; it is just not a *level* relationship a spread can capture.

---

## 9. Against the initial hypotheses

The pre-registration named three conditions and made two predictions.

| Pre-registered | Status | Reading |
|---|---|---|
| **(1)** OOS net Sharpe > 0.5 | **Not yet tested** — but in-sample is +0.140, so effectively decided | As predicted |
| **(2)** Median IS net Sharpe across all 18 > 0 | **PASSES at +0.0284** | See below — the criterion was badly written |
| **(3)** Phase 5 bootstrap p < 0.05 | Not yet tested | — |
| **Prediction:** "I expect (1) to fail" | On track to be correct | — |
| **Prediction:** Phase 3 regime gap small and unsigned | **WRONG.** Gap +0.768, robust | Reported as wrong |
| **Accepted risk:** "the spread may well fail to be stationary over much of the sample" | **Confirmed, and worse than expected** — it fails over *all* of the sample | — |

### Condition (2) passes the letter and fails the spirit

Median net Sharpe is +0.0284, which is greater than zero, so the condition as written is
met. It should not be counted as evidence of anything. A median Sharpe of +0.03 over
thirty-five years is indistinguishable from zero, and I wrote the condition with only a
sign test and no magnitude.

That is a flaw in my own pre-registration, found by it passing rather than failing, and
it goes in the writeup as such. The correct form would have been a threshold — median
> 0.2, say — or better, a comparison against the bootstrap null distribution, which is
what Phase 5 does properly.

The lesson is worth more than the number: **a pre-registered criterion is only as good as
its specification, and the time to notice a weak one is when it passes.**

---

## 10. Still open

1. The out-of-sample run — one configuration, once. Not yet unlocked.
2. Phase 4, short interest for both legs (Nasdaq endpoint confirmed working, 24
   fortnightly observations each).
3. Phase 5, joint block bootstrap as a null-hypothesis test: 1,000 paths, block length
   10, giving an empirical p-value for the realised Sharpe.
4. The writeup and the AI usage disclosure.
