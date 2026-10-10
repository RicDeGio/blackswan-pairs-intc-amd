# Pre-registration — BlackSwanQuants take-home

**Riccardo De Giorgio** · 2026-10-10

**Written at 2026-10-10 09:30 CEST, before loading any price data for this project.**
**Committed before Phase 1. Not edited afterwards** (corrections, if any, are appended
at the bottom under "Amendments", with a timestamp, never applied in place).

The point of this file is to make one claim checkable at the end of the day: that the
number of configurations I tried, and the rule by which I picked the one I report, were
both fixed in advance rather than reconstructed after seeing the results.

---

## 1. Pair

**INTC / AMD** (Intel / Advanced Micro Devices), both Nasdaq-listed.

Chosen *a priori*, before any diagnostic, on one non-performance criterion: it is the
only one of the three suggested pairs where the Phase 4 short-interest source covers
**both** legs. Verified at 09:25 before committing to it, by calling
`api.nasdaq.com/api/quote/<T>/short-interest` once per candidate ticker and counting
rows returned:

| Ticker | Rows | Usable |
|---|---|---|
| AMD  | 24 | yes |
| INTC | 24 | yes |
| PEP  | 24 | yes |
| KO   | 0  | no (NYSE) |

That call returned only row counts and settlement dates; no price or spread
diagnostic was computed on any candidate pair before fixing the choice.

I did **not** run ADF, correlation, or any spread test on the three candidate pairs and
then keep the best-looking one. If diagnostics for KO/PEP and XOM/CVX appear anywhere
in the final deliverable, they are descriptive context produced *after* this file was
committed, and they did not influence the choice.

**Known risk, accepted in advance:** the INTC/AMD relationship is widely understood to
have broken down (AMD's Ryzen launch in 2017, Intel's decline from 2021). The spread may
well fail to be stationary over much of the sample. I am accepting a higher chance of a
negative result in exchange for a complete Phase 4 and a Phase 3 that has a real
structural break to find. **A negative, well-explained result is the deliverable in that
case** — I will not switch pairs to find something that works.

## 2. Sample and split

- **Data:** daily close from Yahoo Finance (`yfinance`), full available history for both
  tickers, whatever that turns out to be. Adjusted for splits and dividends.
- **In-sample (IS):** data start → **2014-12-31**
- **Out-of-sample (OOS):** **2015-01-01** → data end

The split is a fixed calendar date, chosen before knowing the data start date, so that
knowledge of the sample length could not influence where it falls. It is roughly the
last 25% of history if Yahoo serves data from the 1980s, and it places the 2017 Ryzen
regime change **inside the OOS period** — i.e. it makes the test harder, not easier.

**OOS access is locked in code**, not by discipline alone: the loader truncates at the
split date and raises `OutOfSampleLockedError` unless explicitly unlocked. The unlock is
a one-way action, logged with a timestamp to `outputs/experiments.sqlite`. The intended
unlock time is the 13:15–14:45 block, after the IS configuration is frozen.

## 3. Hedge ratio

Static OLS, `log(INTC) = alpha + beta * log(AMD) + residual`, **estimated on IS data
only** and then held fixed for the OOS period. Log prices rather than raw prices, so
beta is an elasticity and the spread is scale-free across a sample where both prices
move by more than an order of magnitude.

The hedge ratio is **not** a swept parameter: one estimate, one value.

Phase 3 re-estimates beta on a rolling window, but that is a *diagnostic* of stability,
not an alternative strategy to be compared and picked from.

## 4. The complete parameter grid

Everything I intend to test, declared now. **18 configurations.**

| Parameter | Values | Count |
|---|---|---|
| Entry threshold (z) | 1.5, 2.0, 2.5 | 3 |
| Exit threshold (z) | 0.0, 0.5 | 2 |
| Rolling window for z-score mean and sd (trading days) | 60, 120, 250 | 3 |

**Fixed, not swept** (declared now so they cannot become hidden free parameters):

- Transaction cost: **5 bps one-way** per leg of traded notional, charged on turnover.
- Execution lag: 1 day. A z-score computed on close of *t* trades the return of *t+1*.
- Position sizing: dollar-neutral, +1 unit INTC against -beta units AMD, gross exposure
  normalised to 1. No volatility targeting, no leverage beyond that.
- No stop-loss, no time-based exit, no maximum holding period.
- Rolling z-score statistics use a trailing window ending at *t-1*.

If I end up running anything outside this grid, it gets appended under "Amendments"
below with a timestamp and a reason, and the total trial count used for the Deflated
Sharpe goes up accordingly. The reported `n_trials` will be the honest total, not 18 by
default.

## 5. Selection rule, fixed in advance

From the 18 IS results I will report **the configuration with the highest in-sample net
Sharpe**, and run that single configuration on the OOS period **once**.

I will report alongside it, in the same table, **all 18 IS results** and the **median**
IS Sharpe across the grid. The median is the honest summary: if the best config has
Sharpe 2.0 and the median is 0.1, the grid is noise with a lucky corner, and I will say
exactly that.

## 6. What counts as a positive result

Declared now so I cannot move the bar later. The result is "the signal looks real" only
if **all three** hold:

1. **OOS net Sharpe > 0.5** on the single frozen configuration.
2. **Median IS net Sharpe across the full 18-config grid > 0** — not just the best corner.
3. **Phase 5 bootstrap-null p-value < 0.05**: the realised Sharpe sits outside the
   distribution of Sharpes obtained by re-running the same signal on joint block-bootstrap
   paths, which preserve correlation and volatility clustering but destroy long-run
   cointegration.

Anything less than all three is reported as "did not survive", with the reasoning.

I expect, writing this before seeing anything, that **(1) will fail** for this pair on
this split. If it passes I will be more suspicious of it, not less.

## 7. Phase choices from the menus

| Phase | Option taken | Why |
|---|---|---|
| 3 — stability | **Medium**: rolling hedge ratio + rolling ADF on the spread | Rolling return correlation can stay high while the *level* relationship breaks, which is precisely the failure mode expected for this pair. The simple option would miss it. |
| 5 — simulation | **Simple**: joint block bootstrap, used as a null-hypothesis test | An OU process calibrated on the historical spread assumes the mean reversion being tested. The bootstrap preserves correlation and volatility clustering but destroys long-run cointegration, so it gives a distribution of Sharpe *under the null of no cointegration* and therefore an empirical p-value. OU is listed as future work. |

Block length for the bootstrap: **10 trading days**, declared now. Number of paths: 1000.

## 8. Phases I am prepared to drop

In priority order, if the clock runs out. Declared now so the decision is not rationalised
later as "that phase wasn't interesting anyway":

1. Optional extensions (Phase 6) — dropped by default, attempted only if everything else is closed.
2. Phase 4 (short interest) — 12 months of bi-monthly data against a multi-decade spread
   is thin; a clean "nothing detectable at this sample size, here is the power calculation"
   is the expected outcome and is cheap to write.
3. Phase 5 reduced from 1000 paths to 200 if compute time bites.

Phases 1, 2 and 3 are not droppable. Phase 2's validation is not droppable under any
circumstance — it is the point of the exercise.

---

## Amendments

*(append-only; each entry timestamped, with what changed and why)*

### 2026-10-10 10:25 CEST — Phase 3 regime rule, declared before computing it

Section 7 fixed the Phase 3 *method* (rolling hedge ratio + rolling ADF) but not the
rule for turning its output into a "weak relationship" flag. That rule is a free
parameter, so it is fixed here, before the rolling statistics are computed, rather than
after seeing which cut produces the sharpest contrast.

**Rolling estimation.** Window of **500 trading days** (about two years) for both the
rolling OLS beta and the rolling ADF, re-estimated every **10 trading days**. The step
is for compute time only; a two-year window moves negligibly in ten days.

**The flag.** An absolute threshold is useless for this pair — the full-sample ADF
p-value is 0.944, so any fixed cutoff flags essentially every day and the comparison is
vacuous. The rule is therefore **relative and symmetric**, with no cutoff to tune:

- **Weak regime:** days whose rolling ADF p-value falls in the **top tercile** (least
  stationary third) of the in-sample distribution.
- **Strong regime:** days in the **bottom tercile** (most stationary third).
- The middle tercile is reported but excluded from the comparison.

Terciles are fixed by construction, so this rule cannot be tuned to manufacture a
contrast. The absolute picture is reported alongside it: the fraction of windows whose
rolling ADF p-value is below 0.05 at all.

**The test.** Compare the frozen Phase 2 configuration (entry 1.5, exit 0.5, window 60)
on strong-regime days against weak-regime days, in-sample, reporting the net Sharpe and
the mean daily return of each group.

**Prediction, written before running it:** the strong/weak contrast will be **small and
not clearly signed**. If the signal were capturing real cointegration it should do
visibly worse when the relationship is weakest; if it is capturing the rolling window's
own mechanics, as Phase 2b's window pattern suggests, the regime split should barely
matter. I expect the latter.

This adds **no trials** to the count in section 4: no strategy configuration outside the
declared eighteen is evaluated. The frozen configuration is re-run on subsets of the
same in-sample period it was already run on.

### 2026-10-10 10:40 CEST — Phase 5 design, declared before running it

Section 7 fixed the method (joint block bootstrap), the block length (10 trading days)
and the number of paths (1000). It did not say *what* gets re-run on each synthetic
path, which changes what the resulting p-value means. Fixed here, before running.

**Reordering.** Phase 5 now runs **before** the out-of-sample unlock, and Phase 4
**after** it. The bootstrap resamples in-sample returns only, so it needs nothing that
is withheld, and it settles condition (3) without touching the locked period. Phase 4
has the opposite constraint: the Nasdaq short-interest source covers a rolling twelve
months, which falls entirely inside the out-of-sample window, so any analysis of it
against the spread requires the unlock. Running Phase 4 first would have been a
back-door look at the withheld period. Caught by the user, not by me.

**Construction.** Resample blocks of 10 consecutive days from the in-sample daily
returns of both legs, taking **the same block from both series at once**, with
replacement, stitched to the original length and converted back to price paths from the
same starting prices. Taking blocks jointly preserves the contemporaneous correlation
and each leg's volatility clustering, while destroying any long-run level relationship —
which is exactly the null being tested.

**Two tests, both on the same 1000 paths.**

- **Test A — the frozen configuration.** Run entry 1.5 / exit 0.5 / window 60 on each
  synthetic path and compare the realised in-sample net Sharpe of +0.1402 against the
  resulting distribution.
- **Test B — the whole procedure, mirrored.** On each synthetic path, re-fit the hedge
  ratio by OLS on that path, run all eighteen declared configurations, and keep the
  best. Compare the realised best-of-eighteen (+0.1402) against the distribution of
  synthetic bests.

**Test B is the one that settles condition (3).** Test A asks whether one configuration
beats noise; Test B asks whether *the procedure actually followed* — fit a beta, try
eighteen settings, keep the winner — beats noise. The second is the honest question,
because it is what was done. It is a bootstrap analogue of the Deflated Sharpe, and
unlike the Deflated Sharpe it makes no distributional assumption.

The hedge ratio is re-fitted per path rather than held at 0.6939, so that the synthetic
pipeline mirrors the real one at every step including the estimation of beta.

**p-value.** One-sided: the fraction of synthetic paths whose Sharpe is greater than or
equal to the realised one. Reported for both tests.

**This adds no trials.** No new configuration is evaluated on real data; the eighteen
declared configurations are re-run on synthetic data.

**Prediction, written before running:** the realised +0.1402 will sit comfortably inside
both null distributions, with Test B's p-value somewhere around 0.3 to 0.6 — that is,
the procedure applied to pure noise will routinely produce a best-of-eighteen Sharpe at
or above what the real data produced. I expect condition (3) to fail.

### 2026-10-10 13:20 CEST — Phase 4 tests, declared before computing them

The source gives **24 fortnightly observations per leg**, 2025-10-15 to 2026-09-30, so
23 changes. That is a small enough sample that the choice of what to correlate with what
is the whole analysis: between levels and changes, three short-interest constructions
(INTC, AMD, relative), and contemporaneous versus lagged alignment, there are well over
a dozen defensible pairings, and at n=23 roughly one in twenty will clear p<0.05 on
noise. Fixing the list now is the only way the resulting p-values mean anything.

**Exactly four tests, no others:**

1. Change in **relative** short interest, `Δ[log SI_INTC − log SI_AMD]`, against the
   **contemporaneous** change in the spread over the same fortnight. Descriptive.
2. The same change against the **next** fortnight's spread change, aligned to the
   **publication** date rather than the settlement date. This is the only tradeable
   version, because short interest is published about eight business days after it
   settles and is not knowable before then.
3. **Level** of relative short interest against the **level** of the spread z-score,
   contemporaneous. Descriptive.
4. Change in **combined** short interest across both legs against the **absolute** size
   of the spread move over the same fortnight — does crowding coincide with bigger
   dislocations?

**Multiplicity.** Four pre-declared tests, so the Bonferroni threshold is 0.0125, and
both the raw and the adjusted verdict are reported. No test outside this list is run; if
one is, it is appended here first.

**Power, computed before looking.** At n=23 and α=0.05 two-sided, the smallest
correlation that reaches significance is |r| ≈ 0.41, and 80% power requires a true
|r| ≈ 0.55. The honest framing is therefore fixed in advance: **this sample can only
detect a very strong relationship.** A null result means "nothing of that size is here",
never "nothing is here". That sentence goes in the writeup whatever the numbers do.

**This adds no trials to the strategy count.** No configuration is evaluated; these are
associations between two observed series.

**Prediction, written before running:** nothing survives Bonferroni. Twelve months
against a spread whose half-life is measured in decades is not a window in which the
two could plausibly line up, and the sample is too small to show it if they did.

### 2026-10-10 13:50 CEST — Fine parameter sensitivity, declared before running

The brief's third validation bullet asks how sensitive the result is to **small** changes
in the threshold and the lookback. The declared grid answers that only coarsely: entry
moves in steps of 0.5 and the window jumps 60 → 120 → 250. Those are not small changes,
and the bullet deserves a direct answer rather than an inference from eighteen points.

**Status of these runs.** They are **not selection trials and cannot be.** The
configuration was frozen at 10:17:50 and the out-of-sample run happened at 11:13:12;
both are timestamped in the registry and neither can be revised by anything computed
now. Nothing here changes what is reported as the result. They are logged with
`sample="IS_sens"` / `sample="OOS_sens"` so a reader can separate them from the
eighteen trials that drove the selection, and the Deflated Sharpe continues to discount
18, not 18 plus this scan.

**The scan.** Entry from 1.0 to 3.0 in steps of 0.1 (21 values) crossed with the z-score
window from 20 to 300 in steps of 10 (29 values), exit held at the frozen 0.5: 609
configurations. Run on the in-sample period and, separately, on the out-of-sample
period. Plus a one-dimensional slice over exit from 0.0 to 1.4 in steps of 0.1 at the
frozen entry and window.

**Four things reported, fixed now:**

1. The share of the neighbourhood whose net Sharpe has the **opposite sign** to the
   frozen configuration's.
2. How far the parameters must move from the frozen point before the in-sample Sharpe
   **halves** — in grid steps, so "a tiny change" has a number attached.
3. The **rank** of the frozen configuration within the fine grid. It was the best of the
   coarse eighteen by construction; if it is unremarkable among 609 neighbours, the
   coarse win was a sampling artefact.
4. The **correlation between the in-sample and out-of-sample Sharpe surfaces** across
   all 609 cells. This is the sharpest of the four: if the parameter landscape carried
   real information, settings that worked in-sample should tend to work out-of-sample
   and the correlation should be clearly positive. If it is near zero, the in-sample
   surface is noise and picking a point on it was never going to generalise.

**Showing the out-of-sample surface is reporting, not optimising.** The frozen
configuration was selected and run before this existed, and no result is being revised.
Its purpose is the opposite of a search: to show whether the failure is uniform across
the parameter space or peculiar to one point.

**Prediction, written before running:** the frozen point will not stand out among its
609 neighbours, a large minority of the neighbourhood will carry the opposite sign, and
the IS/OOS surface correlation will be near zero — somewhere in -0.2 to +0.2.

### 2026-10-10 14:25 CEST — Walk-forward extension, declared before running

Optional extension from section 6 of the brief: *"replace the single in-sample /
out-of-sample split with a rolling walk-forward validation."* Chosen over the other
three because it tests a claim this project already made on weaker evidence — that the
signal had died by 1990, inside the training period, and that a single split could not
reveal it. A walk-forward either demonstrates that or contradicts it.

**Declared design, fixed now:**

- **Rolling** training window of **10 years (2,520 trading days)**, not expanding. Phase 3
  established that the relationship is unstable, so a model that keeps thirty-five-year-old
  data in its training set is not what anyone would actually run. Expanding would also
  bury the 1990 break under the 1980s forever, which is the thing being tested.
- **Test window 1 year (252 days)**, stepping forward 252 days per fold. About 36 folds
  across 1980-2026.
- Within each training fold: **re-fit beta on that fold's data**, run all eighteen
  declared configurations, keep the highest net Sharpe. The same selection rule as the
  main study, applied honestly at each point in time.
- Apply that fold's beta and configuration to the following year, warmed up on the
  training window so the z-score is defined from day one of the test.
- Stitch the test-fold returns into one continuous curve. That curve is the walk-forward
  result; no observation in it was ever used to choose the parameters that traded it.
- Costs 5 bps one-way, execution lag 1 day, as everywhere else.

**Status.** An extension, run after the core is complete and after the unlock. It adds no
selection trials to the main study: the Deflated Sharpe continues to discount the
eighteen in-sample trials. These runs are logged under `sample="WF"`.

**Three things reported, fixed now:**

1. The **Sharpe of the stitched walk-forward curve**, against the +0.1402 the single
   in-sample split produced.
2. The **correlation across folds between training Sharpe and the following year's test
   Sharpe.** If selection carried information, folds that looked good in training would
   tend to do better in the year after. This is the walk-forward version of the surface
   correlation, and it is the number that matters most.
3. **The year a practitioner following this process would have stopped**, defined in
   advance as the first year in which the stitched curve's trailing five-year Sharpe
   went negative and never recovered above zero afterwards.

**Prediction, written before running:** the stitched Sharpe will be at or below zero; the
train/test fold correlation will be near zero; and the stop year will fall in the first
half of the 1990s, consistent with the decade table from the out-of-sample run. If the
stop year lands in the 1990s it means a walk-forward would have rejected this signal
roughly twenty years before the pre-registered split even begins, which would make the
single-split design, not just the strategy, the thing that failed.

### 2026-10-10 15:30 CEST — KO/PEP as a method control, declared before running

**What this is.** The identical Phase 2a diagnostic — OLS hedge ratio on in-sample log
prices, ADF, half-life, mean crossings, seven-year sub-periods — run on **KO/PEP**
through the same code, the same split date and the same settings as INTC/AMD.

**What it is not.** It is not a search for a pair that works, and it does not replace
INTC/AMD as the result. INTC/AMD was fixed at 09:30 and stays the study; this is a
control on the instrument.

**Why it is worth the time.** Today's negative result is ambiguous between two readings:
*this pair is not cointegrated*, and *this pipeline would find nothing anywhere*. Those
have very different implications and the data cannot separate them. Running the same
code on a pair that textbooks treat as the canonical cointegrated example resolves the
ambiguity in whichever direction it falls:

- If KO/PEP shows clear stationarity, the instrument works and the INTC/AMD result is a
  property of INTC/AMD.
- If KO/PEP also fails, that is more interesting still, and it would mean the negative
  finding should be stated far more cautiously than I currently state it.

Either way the writeup gets stronger, which is the test of whether a control is worth
running.

**Trial accounting, stated explicitly so it is not assumed.** KO/PEP is a **different
hypothesis about a different pair**, not another attempt at the INTC/AMD hypothesis. The
Deflated Sharpe for INTC/AMD therefore continues to discount **18** trials and is not
recomputed against an inflated total. The distinction that matters for multiplicity is
whether a run could have been *selected as the reported result*: no KO/PEP run can be,
because the reported result was frozen at 10:17:50 and run out-of-sample at 11:13:12.
Runs are logged with their own sample tags so the two studies never pool.

**Whether I will also backtest it — the gate, fixed now so it is not chosen afterwards.**
I will run the eighteen-configuration backtest on KO/PEP **only if both** hold on the
in-sample diagnostic:

1. ADF p-value **< 0.05**, and
2. half-life **< 252 trading days** (one year).

Both are needed. A spread can be statistically stationary and still revert too slowly to
trade on a z-score, which is exactly the trap INTC/AMD's 57-year half-life represents. If
either fails, **the diagnostic is the result** and no backtest is run — reporting that a
control pair also has no tradeable spread is a finding, not a gap.

If the gate opens: eighteen configurations identical to the declared INTC/AMD grid,
logged under `sample="IS_KOPEP"`, with its own out-of-sample lock and its own freeze
event before any out-of-sample access.

**Prediction, written before running.** KO/PEP will look dramatically healthier than
INTC/AMD on every descriptive measure: R² above 0.90 against 0.07, mean crossings in the
dozens or hundreds against 5, and a half-life in months rather than decades. On the
formal test I am genuinely unsure and will not pretend otherwise: I expect ADF p
**below 0.20 but I would not bet on it clearing 0.05**, because thirty-five years is long
enough for even a strong consumer-staples relationship to drift, and because the same
Engle-Granger caveat applies — the critical values are optimistic when beta is fitted on
the data whose residual is tested. My best guess is that **the gate does not open**, on
the half-life criterion if not on the p-value.

**Window, settled before running (15:32).** KO/PEP has usable history from 1972-06-01,
eight years longer than INTC/AMD's 1980-03-17. The control runs on the **matched window,
1980-03-17 onward**, so the pair is the only thing that differs between the two studies;
a control that also changed the sample period would not isolate what it is meant to
isolate. The full-history numbers are computed in the same pass and reported as context,
not as the control.

### 2026-10-10 15:35 CEST — Kalman filter extension, declared before running

Section 6 extension: replace the single static OLS hedge ratio with a Kalman filter that
updates beta continuously, and see whether it improves on the static version.

**Every free parameter fixed now, because this extension has several and choosing them
by result would be a search wearing a filter's clothes.**

- **Model.** Observation `log(INTC)_t = alpha_t + beta_t * log(AMD)_t + e_t`; state
  `[alpha, beta]` following a random walk. The one-step-ahead prediction error `e_t`
  uses the state estimated through *t-1* only, so there is no look-ahead.
- **delta = 1e-4**, the standard value in the pairs-trading literature, giving process
  noise `Q = delta/(1-delta) * I`. **One value, no tuning.** It is taken from the
  literature precisely so it cannot be chosen by performance.
- **Observation variance R** = the residual variance of the in-sample OLS fit. Estimated
  on in-sample data only and held fixed, so it is not a free parameter either.
- **Initial state** = the in-sample OLS `[alpha, beta]`, with a diffuse `P0 = I`.
- **Signal.** The same entry 1.5 / exit 0.5 / 60-day z-score and 5 bps one-way as the
  frozen configuration, applied to the Kalman residual. This isolates the one variable
  under test: everything except how beta is estimated stays identical.
- Reported alongside: the canonical Chan formulation, `e_t / sqrt(S_t)` used directly as
  the z-score with no rolling window. Both are reported, neither is selected.

**Trial accounting.** No configuration is selected here; the frozen settings are
re-applied with a different beta estimator. The INTC/AMD Deflated Sharpe still discounts
18 trials. Logged under `sample="KALMAN"`.

**Prediction, written before running.** It will do **worse than the static version**, and
I would be surprised to be wrong. The walk-forward already ran this experiment at annual
frequency: re-estimating beta once a year took the stitched Sharpe from +0.1402 to
+0.0749. A Kalman filter re-estimates it every day. Adaptive hedging helps when a real
relationship drifts; when there is no relationship, as the KO/PEP control now confirms is
the case here, an adaptive beta chases noise and pays turnover for the privilege.

Concretely: **in-sample net Sharpe below +0.1402**, out-of-sample still at or below zero,
and turnover above the static version's 13.7x. If instead the Kalman version is clearly
better, that would be evidence of a drifting relationship the static fit was missing, and
I would have to revisit the Phase 3 conclusion rather than explain it away.

### 2026-10-10 15:45 CEST — Overriding my own gate on KO/PEP, at the user's direction

**The gate said no and I am running it anyway. That is recorded here, not glossed.**

The 15:30 amendment made the KO/PEP backtest conditional on ADF p < 0.05 *and* half-life
< 252 days. Both failed: 0.2108 and 380 days. Under the rule as written, the diagnostic
was the result and no backtest should follow. The user has directed that the full
pipeline be run. I am doing it, and this amendment exists so that nobody — including me
in an hour — can read the result as though the gate had opened.

**What changes, and what does not.** What changes is the *purpose*. The gate existed to
stop a marginal diagnostic from licensing a strategy search, and that remains the right
default. But there is a second question the gate's own logic raises and cannot answer:

> I asserted that a spread with ADF p = 0.21 and a 380-day half-life is not tradeable.
> **Is that assertion true?**

Running the full pipeline on KO/PEP tests *my gate*, not the market. If the gate's logic
is sound, KO/PEP should fail out-of-sample too, despite looking 14x to 37x healthier on
every descriptive measure. If instead it works, the gate was too strict and I will say so
— that is a finding about my own method, which is worth more than another confirmation.

**What does not change: this is not a hunt for a pair that works.** INTC/AMD remains the
study. KO/PEP remains a control. If KO/PEP turns out profitable out-of-sample, it is
**not** the headline, it is a result obtained past a closed gate by someone who had
already seen the diagnostic, and it will be labelled that way wherever it appears.

**Discipline applied unchanged.**

- The same eighteen configurations: entry {1.5, 2.0, 2.5} × exit {0.0, 0.5} × window
  {60, 120, 250}. No others. Logged under `sample="IS_KOPEP"`.
- The same selection rule: highest in-sample net Sharpe, applied mechanically.
- The same split date, 2015-01-01, and the same 5 bps one-way with a one-day lag.
- **Its own out-of-sample lock, its own freeze event, and its own unlock event**
  (`oos_unlock_kopep`), so the INTC/AMD evidence trail stays at three accesses and the
  two studies never pool.
- The INTC/AMD Deflated Sharpe still discounts 18. KO/PEP gets its own, discounting its
  own 18.

**Prediction, written before running.** KO/PEP will look better than INTC/AMD in-sample
and **still fail out-of-sample**. Specifically: in-sample net Sharpe above +0.1402, and
out-of-sample below +0.5. The reasoning is the gate's own: a 380-day half-life cannot be
harvested by a 60-to-250-day z-score — the signal would be entering and exiting several
times inside a single reversion — and 5 bps on the resulting turnover will take whatever
is left. If I am wrong and KO/PEP clears +0.5 out-of-sample, then the half-life criterion
in my gate was badly calibrated and the writeup says so.

### 2026-10-10 15:55 CEST — Diagnosing KO/PEP's out-of-sample collapse

KO/PEP went from +0.6901 in-sample to -0.4263 out-of-sample. Two stories fit that, and
they have different implications:

**(a) The relationship broke.** The cointegration that existed over 1980-2014 stopped
holding. Then the failure is about KO and PEP, and says nothing general.

**(b) The half-life lengthened past what the signal can hold.** The relationship is
intact but reverts more slowly, so a 60-day z-score enters and exits several times
inside one reversion and books the noise instead of the move. Then the failure is about
the *signal design*, and generalises to any z-score traded on a slow spread.

A third possibility has to be on the list or the test is rigged:

**(c) Neither — the in-sample result was never real.** 18 of 18 positive is suggestive
but a genuinely mean-reverting spread makes money in-sample close to by construction,
because the level it reverts to is estimated from that same sample.

**The discriminator, fixed before computing it.** All diagnostics run on the
out-of-sample period using the **in-sample beta unchanged**, so the comparison is
like-for-like with the Phase 2a numbers.

- Conclude **(a)** if the out-of-sample spread shows a broken relationship: ADF p
  materially worse than the in-sample 0.2108 (taken as **> 0.5**), **or** out-of-sample
  R² below **0.80** against the in-sample 0.9724, **or** a beta refitted on
  out-of-sample data differing from 1.017 by more than **30%**.
- Conclude **(b)** if those three are all comparable to in-sample **and** the
  out-of-sample half-life exceeds **2x** the in-sample 380 days.
- Conclude **(c)** if the relationship and the half-life are both intact, leaving the
  in-sample performance unexplained by either.
- Both (a) and (b) can hold at once; the report says so if they do.

**Corroborating evidence, declared now rather than picked later.** Mean holding period
per trade against the half-life, in-sample and out-of-sample. If (b) is right, the
holding period should be a small fraction of the half-life in both periods while the
half-life grows — the signal exiting before the reversion completes. Also a rolling
half-life and rolling ADF across the whole span, so the transition is visible rather
than inferred from two endpoints.

**No trials.** No configuration is evaluated; these are descriptive statistics of a
spread whose parameters were fixed hours ago.

**Prediction, written before running.** I expect **(b), with a component of (c)**. The
pair is consumer staples with no obvious structural break in 2015-2026, so a clean
snap of the relationship seems unlikely; but the in-sample half-life of 380 days was
already far beyond what a 60-day window can hold, which is exactly why the gate rejected
it. My guess is the out-of-sample half-life is longer still, and that part of the
in-sample +0.69 was the spread reverting to a mean estimated from the same data.
