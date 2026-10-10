# Findings log — INTC / AMD pairs study

**Riccardo De Giorgio** · 2026-10-10

Running record of what was done and what it showed, written as the work happens.
This is the raw material the half-page writeup gets cut down from; it is not the
writeup itself.

Clock started 2026-10-10 09:00 CEST. Sections 1–9 were written at **10:35**; sections 10
onward were added as the work happened. Final state **14:40, 5h40 elapsed**.

---

## 1. State

*This section was first written at 10:35 and is updated in place, since a stale status
table is worse than none. Everything below section 9 is append-only.*

| | |
|---|---|
| Phases complete | **1, 2a, 2b, 3, 4, 5**, plus the out-of-sample run |
| Extensions | fine parameter sensitivity; rolling walk-forward; KO/PEP method control |
| Declared trials used, INTC/AMD | **18 of 18**, plus 1 out-of-sample confirmation run |
| Out-of-sample accesses | 3 — first at 11:13:12 UTC, three hours after the freeze |
| Tests | 56 passing |
| `ruff check .` | clean |

Registry events, in order: `registry_reset` (08:17 UTC), `data_quality_scan` (08:17),
`is_freeze` (08:17), `oos_unlock` (11:13), `oos_unlock` (11:15), `sensitivity_scan`
(12:10–12:16), `walkforward_extension` (12:27–12:28), `oos_unlock` (12:29).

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

![Both legs indexed, the price ratio, and the rolling return correlation. In-sample only.](outputs/figures/phase1_overview.png)

*Both legs indexed, the price ratio, and the rolling return correlation. In-sample only.*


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

![The spread crosses its own mean once in thirty-five years. The z-score below it looks like a textbook entry signal. Both panels are of the same series.](outputs/figures/phase2_spread.png)

*The spread crosses its own mean once in thirty-five years. The z-score below it looks like a textbook entry signal. Both panels are of the same series.*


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

![All eighteen declared configurations, in-sample. The only structure is that shorter windows score better, which is mechanical.](outputs/figures/phase2_sensitivity.png)

*All eighteen declared configurations, in-sample. The only structure is that shorter windows score better, which is mechanical.*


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

![Rolling beta against the single static one the strategy trades, rolling R-squared, and rolling ADF p-value.](outputs/figures/phase3_stability.png)

*Rolling beta against the single static one the strategy trades, rolling R-squared, and rolling ADF p-value.*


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

## 10. Phase 5 — the procedure against its own null

![The realised result against what the same procedure produces on noise. Panel B is the procedure actually followed.](outputs/figures/phase5_null.png)

*The realised result against what the same procedure produces on noise. Panel B is the procedure actually followed.*


Run **before** the unlock: the bootstrap resamples in-sample returns only, so it settles
condition (3) without touching the withheld period. Reordering credit to the user, who
also caught that Phase 4 had to move *after* the unlock (section 12).

1,000 joint block-bootstrap paths, 10-day blocks, seed 20261010. **608 usable; 392
skipped because the procedure could not fit a positive beta on them at all.**

| | Test A: frozen config | Test B: whole procedure |
|---|---|---|
| Null median Sharpe | +0.1016 | **+0.2228** |
| 95th percentile | +0.3688 | +0.4557 |
| Realised | +0.1402 | +0.1402 |
| **p-value** | 0.4171 | **0.7077** |

Test B mirrors what was actually done — re-fit beta, run all eighteen, keep the best —
and is the one that settles condition (3). **The real data did worse than the median
pure-noise path. 71% of noise paths beat it.**

**Selecting the best of eighteen lifts the median null Sharpe from +0.1016 to +0.2228:**
a free +0.1212 for searching harder on data with nothing in it. That is the whole
argument for counting trials, and unlike the Deflated Sharpe it assumes no distribution.

**Why the null sits above zero rather than at it.** The daily change in the spread has
lag-1 autocorrelation **−0.0308**, while INTC and AMD individually are *positively*
autocorrelated (+0.0152, +0.0212). The spread reverts day to day and wanders decade to
decade; 10-day blocks keep the first and destroy the second. **Short-horizon reversion,
not cointegration, is what the signal harvests — and the null harvests just as much.**
This closes the loop with Phase 2b: shorter windows scored better because they harvest
more of exactly this.

---

## 11. The out-of-sample run

![Thirty-five years in, eleven out. All of the in-sample gain is earned before 1990.](outputs/figures/phase2_oos.png)

*Thirty-five years in, eleven out. All of the in-sample gain is earned before 1990.*


Unlocked at **11:13:12 UTC**, three hours after the freeze. One configuration, once.

| | in-sample | out-of-sample |
|---|---|---|
| Period | 1980-03-17 → 2014-12-31 | 2015-01-02 → 2026-10-09 |
| Days | 8,777 | 2,960 |
| **Net Sharpe** | **+0.1402** | **−0.0175** |
| Gross Sharpe | +0.1761 | +0.0109 |
| Total return | +34.8% | −26.2% |
| Max drawdown | −79.7% | −57.8% |
| Annual turnover | 13.7× | 11.9× |

**Condition (1) NOT MET.** The prediction written at 09:30, before any data was loaded,
was correct.

Gross out-of-sample Sharpe is **+0.0109**. The signal has no edge at all; costs on 11.9×
turnover are what make it negative. It is not a strategy that loses — it is a strategy
that does not exist, and paying to trade it makes it lose. Deflated Sharpe 0.0278.

### The equity curve showed what the aggregate hid

| Decade | Sharpe | Total return |
|---|---|---|
| 1980s | **+1.190** | +505.0% |
| 1990s | −0.218 | −50.4% |
| 2000s | −0.134 | −38.5% |
| 2010s | −0.259 | −42.9% |
| 2020s | +0.079 | −5.5% |

In-sample 1980–1989: Sharpe **+1.190**. In-sample 1990–2014: Sharpe **−0.201**, total
return **−77.7%**.

**The entire positive in-sample Sharpe is one decade.** The signal had already failed for
25 years *inside* the training period. A single in-sample/out-of-sample split cannot show
that, which makes the pre-registered design — not only the strategy — a thing that failed.

---

## 12. Phase 4 — short interest

![The four declared tests. Panel 2 is the only tradeable one, and it is the one that loses significance.](outputs/figures/phase4_scatters.png)

*The four declared tests. Panel 2 is the only tradeable one, and it is the one that loses significance.*


Run **after** the unlock, and it had to be. The Nasdaq source serves a rolling twelve
months, which falls entirely inside the withheld period, so analysing it against the
spread needs data that was locked until 11:13. Running it in brief order would have been
a back-door look while the registry still read zero unlocks. **Caught by the user, not by
me.** The lock stops you calling the locked function; it does not stop you reaching the
same data through another source.

24 fortnightly settlements per leg, 2025-10-15 → 2026-09-30, checkpointed because the
endpoint's window rolls.

| Test (all four declared at 13:20) | n | r | p |
|---|---|---|---|
| 1. Δ relative SI vs same-fortnight Δ spread | 23 | **+0.454** | **0.030** |
| 2. Δ relative SI vs next fortnight, publication-lagged | 22 | +0.263 | 0.237 |
| 3. Relative SI level vs z-score level | 24 | +0.344 | 0.100 |
| 4. Δ combined SI vs absolute spread move | 23 | +0.223 | 0.306 |

**1 of 4 clears raw p<0.05; 0 of 4 clear Bonferroni (0.0125).** Prediction held.

The interesting part is the gap between 1 and 2. They measure the same relationship; 2
only makes it tradeable, by aligning on the publication date — about eight business days
after settlement, **more than half a fortnight** — and looking forward. The association
falls from +0.454 to +0.263 and loses significance. **That is what it looks like when
short sellers respond to a dislocation rather than anticipate it.** Aligning on the
settlement date, the easy mistake, would have reported +0.454 as a signal.

**Power, stated before looking.** At n=23 the smallest resolvable |r| is 0.404 and 80%
power needs about 0.55. A null here means nothing of that size is present, never that
nothing is present.

---

## 13. Parameter sensitivity — the brief's third bullet

![609 settings on each period. The out-of-sample panel is reddest where the in-sample panel is bluest.](outputs/figures/phase2_sensitivity_fine.png)

*609 settings on each period. The out-of-sample panel is reddest where the in-sample panel is bluest.*


609 configurations on each period: entry 1.0–3.0 in steps of 0.1 crossed with the z-score
window 20–300 in steps of 10, exit held at 0.5. Post-freeze, so nothing here revises
anything; the Deflated Sharpe still discounts 18 trials.

1. **22% of the 609 neighbours carry the opposite sign.**
2. **The in-sample Sharpe halves within one grid step** — 0.1 of entry, or 10 days of
   window. That is "a tiny change collapses the result" with a number attached.
3. **The chosen point ranks 82 of 609**, the 87th percentile. It won the coarse eighteen
   by construction; among its own neighbours it is ordinary.
4. **The two surfaces correlate −0.220.**

(4) is the sharpest line in the project. Settings that scored well in-sample did slightly
*worse* out-of-sample. The cells are not independent — neighbours share most of their
trades — so the effective sample is far below 609 and the honest reading is "no usable
relationship" rather than "a reliable negative one". Either way:

> The conclusion is not that the chosen point failed. It is that **no point on that
> surface could have been chosen well.**

The figure shows it directly: the out-of-sample panel is reddest exactly where the
in-sample panel is bluest.

---

## 14. Extension — rolling walk-forward

![Lower panel: training Sharpe is a flat line just above +0.3 at every point in history; the year that followed swings between -1.6 and +2.7.](outputs/figures/ext_walkforward.png)

*Lower panel: training Sharpe is a flat line just above +0.3 at every point in history; the year that followed swings between -1.6 and +2.7.*


Chosen from the brief's section 6 because it tests a claim this project had already made
on weaker evidence. Rolling 10-year train, 1-year test, 29 folds, beta and configuration
re-chosen on every training fold by the same rule as the main study.

| | |
|---|---|
| Stitched walk-forward Sharpe | **+0.0749** |
| Total return | **−24.5%** |
| Max drawdown | −64.1% |
| Train/test fold correlation | **−0.160** |
| Mean train → mean test Sharpe | +0.317 → +0.115, decay **−0.202** |
| Folds with positive test Sharpe | 17 of 29 |
| Re-fitted beta range | **0.033 to 1.505** (one fold went negative and sat out) |
| Distinct configurations selected | **11 across 29 folds** |

### It refuted my own claim, and the correction is in the deliverable

In the out-of-sample script I asserted that *"a walk-forward would have rejected it in
1995"*. That was a guess. Running it shows the trailing five-year Sharpe only turns
negative for good in **2025**. A walk-forward re-fits beta and re-picks the configuration
every year, so it **adapts rather than dying — it just never makes money**. The assertion
is corrected in `scripts/phase2_oos.py` and its report rather than quietly dropped.

**A positive Sharpe that still loses 24.5%.** Volatility drag — worth saying out loud,
because a Sharpe quoted alone would have looked survivable.

The lower panel of `ext_walkforward.png` is the finding: training Sharpe is a nearly flat
line just above +0.3 at *every* point from 1990 to 2026, while the year that followed
swings between −1.6 and +2.7. **Training always said the same reassuring thing. The
future said anything at all.**

---

## 15. The prediction record

Six predictions, each written before the corresponding computation.

| # | Written | Outcome |
|---|---|---|
| 1 | 09:30 — condition (1), OOS Sharpe > 0.5, will fail | **correct** (−0.0175) |
| 2 | 10:25 — Phase 3 regime gap small and unsigned | **wrong** (+0.768) |
| 3 | 10:40 — bootstrap p between 0.3 and 0.6 | **wrong** (0.708) |
| 4 | 13:20 — nothing survives Bonferroni in Phase 4 | **correct** |
| 5 | 13:50 — chosen point ordinary, surface ρ within ±0.2 | partly (ρ = −0.220) |
| 6 | 14:25 — walk-forward ≤ 0, stop in the early 1990s | partly (+0.075, **stop 2025**) |

Two correct, two wrong, two partial. The one that mattered most — written before a single
price was loaded — was correct. A mixed record is the only evidence that the predictions
were genuine rather than written afterwards.

---

## 16. Deviations from the declared plan

Recorded because a pre-registration is worth only what its deviations are worth.

1. **The registry was reset once**, at 10:17, after the first grid run logged all 18
   trials and then crashed on a wrong keyword to `psr()`. Re-running would have shown 36
   rows for 18 distinct configurations. The reset is logged as a `registry_reset` event
   carrying that explanation.
2. **The out-of-sample period was accessed three times**, at 11:13:12, 11:15:11 and
   12:29:02 UTC. The first is the real one. The other two regenerated report text after
   adding the decade table and after correcting the walk-forward claim; no parameter
   changed in either. All three are logged, and the first came three hours after the
   freeze.
3. **The sensitivity runs were logged as a summary event, not as individual rows.** The
   13:50 amendment said they would be tagged `sample="IS_sens"` / `"OOS_sens"` in the
   trials table. They are instead one `sensitivity_scan` event carrying the counts and
   the reason. The intent — that a reader can separate them from the eighteen selection
   trials — is met; the mechanism differs from what was written.
4. **The out-of-sample lock is a speed bump, not a sandbox.** `load_pair()` returns the
   full history; only `out_of_sample()` is guarded. Every phase in fact went through
   `in_sample()` and the timestamps document it, but the lock protects against accident,
   not determination. What it provides is evidence, not proof.

---

## 18. Extension — KO/PEP as a method control

![Identical code, identical window. Only the tickers differ.](outputs/figures/ext_control_kopep.png)

*Identical code, identical window. Only the tickers differ.*


Identical code, identical window (1980-03-17 to 2014-12-31), identical settings. The
only thing that differs is which two tickers went in.

| | KO/PEP (control) | INTC/AMD (study) |
|---|---|---|
| beta | 1.0170 | 0.6939 |
| **R-squared** | **0.9724** | 0.0699 |
| **ADF p-value** | **0.2108** | 0.9449 |
| **Half-life** | **380 days** | 14,277 days |
| **Mean crossings** | **113** | 5 |
| Spread sd | 0.2543 | 1.6685 |

**Why this was worth the hour.** The INTC/AMD result on its own is ambiguous between
*this pair is not cointegrated* and *this pipeline would find nothing anywhere*. The data
cannot separate those, and they have very different implications. Running the same code
on the canonical textbook pair does separate them: **14x on R-squared, 23x on crossings,
37x on half-life.** The instrument detects structure when structure is there, so
INTC/AMD's negative result is a property of INTC/AMD.

**The gate closed, as declared.** The 15:30 amendment required ADF p < 0.05 *and*
half-life < 252 days before any backtest. Both failed (0.2108 and 380 days), so no
backtest was run. That is the pre-registered outcome rather than a gap: a spread can be
statistically stationary and still revert too slowly to trade on a z-score, so the
two-condition gate was there precisely to stop a marginal p-value from licensing a
strategy.

**The more interesting half.** Even the textbook pair does not clear a 5% stationarity
test over thirty-five years. p = 0.2108. The control ranks the two pairs correctly while
saying that long-run equity cointegration is fragile even in the canonical example — a
better reason to be sceptical of the whole approach than anything INTC/AMD alone could
show. It also means my framing of KO/PEP as "the pair that works" would have been wrong;
it is the pair that works *better*, which is not the same claim.

**Trial accounting, stated rather than assumed.** KO/PEP is a different hypothesis about
a different pair, not another attempt at the INTC/AMD hypothesis. The Deflated Sharpe for
INTC/AMD still discounts **18** trials and is not recomputed against an inflated total.
The test for multiplicity is whether a run could have been selected as the reported
result; none of these could, because that result was frozen at 10:17:50 and run
out-of-sample at 11:13:12.

**Context, not control.** KO/PEP has data from 1972, eight years more than INTC/AMD. On
its own full in-sample window (10,743 days) it gives R-squared 0.9796, ADF p 0.1688,
half-life 383 days, 161 crossings — slightly better, same conclusion. The control uses
the matched window because changing two things at once measures neither.

---

## 19. Extension - Kalman filter for a time-varying hedge ratio

![A hedge ratio that moves every day against one that never moves. The canonical formulation declines to trade at all.](outputs/figures/ext_kalman.png)

*A hedge ratio that moves every day against one that never moves. The canonical formulation declines to trade at all.*


Same question as the walk-forward, asked at a third frequency. The static fit never
updates beta; the walk-forward updated it annually; the Kalman filter updates it every
day. Everything else identical to the frozen configuration, so beta estimation is the
only variable. delta = 1e-4 from the literature rather than tuned, observation variance
and initial state from the in-sample OLS fit.

| | in-sample | out-of-sample | turnover |
|---|---|---|---|
| static OLS | +0.1402 | -0.0175 | 13.7x |
| Kalman + 60-day rolling z | +0.0381 | **+0.1902** | 14.3x |
| Kalman + own forecast sd | never opens a position | - | - |

Filtered beta runs **-0.300 to 1.198** against a static 0.694, and is negative on 1% of
days; those days are forced flat rather than hedged backwards.

### The prediction did not hold, and the first verdict was self-serving

The 15:35 prediction had three parts. The first implementation checked only the
in-sample one and printed "held". That is precisely the failure this project is about,
and it is now scored part by part:

| Claim | Outcome |
|---|---|
| in-sample below +0.1402 | HELD (+0.038) |
| turnover above 13.7x | HELD (14.3x) |
| out-of-sample at or below zero | **FAILED** (+0.190) |

**2 of 3, so it did not hold.** The out-of-sample figure is reported with its context
rather than buried or celebrated: one standard error on a Sharpe over 11.7 years is
about **0.29**, so +0.190 is not distinguishable from zero. More to the point, the two
samples **disagree about the sign** of the improvement - in-sample says adapting beta
hurts, out-of-sample says it helps. Two samples disagreeing on sign is what noise looks
like, and that is the reading, not a point for either side.

### The canonical formulation refusing to trade is a result

`e_t / sqrt(S_t)` opens no position in 46 years. The observation variance inherited from
the in-sample OLS residuals is **2.78**, a direct consequence of R-squared 0.07, so the
filter's own forecast variance declares every deviation to be inside expected noise and
the z-score peaks at 0.97 against an entry of 1.5. The canonical version declines to
trade a pair with no relationship - arguably better behaviour than the rolling-window
version, which happily trades it 332 times.

---

## 20. Extensions not run, and why

Not a time question: this was decided at 15:40 with hours of the window left.

**A basket of 3+ assets.** Widening a spread presumes a two-asset spread worth widening.
With ADF p = 0.944 there is none, so a basket would quietly substitute a different
hypothesis while looking like an extension of this one, and whatever it returned could
not be attributed to anything this study established. It is the least informative of the
four extensions given what the core found. Padding the deliverable with it would have
worked against the criterion the brief says it weighs most.

---

## 21. The control pair, given the full pipeline - and the inversion

![A reviewer shown only the upper panel would fund it.](outputs/figures/ext_kopep_pipeline.png)

*A reviewer shown only the upper panel would fund it.*


Run **past a gate that said no**. The 15:30 gate required ADF p < 0.05 and half-life <
252 days before any KO/PEP backtest; it got 0.2108 and 380 days, so under the rule as
written the diagnostic was the result. The user directed that the full pipeline be run,
and the 15:45 amendment records that as an override rather than glossing it. The purpose
changed with it: this tests **my own gate's logic**, not whether KO/PEP is profitable.

| | in-sample | out-of-sample |
|---|---|---|
| **KO/PEP (control)** | **+0.6901** | **-0.4263** |
| INTC/AMD (study) | +0.1402 | -0.0175 |

In-sample, KO/PEP looks like a real strategy and not marginally so: Sharpe 0.69, total
return **+543%**, equity climbing smoothly from 1 to 6.4 across thirty-five years, and
**18 of 18 configurations positive** with a median of +0.4138. There is no ragged corner
of the grid to be suspicious of; the whole grid works.

Out-of-sample it returns **-24.9%** at Sharpe **-0.4263**. Deflated Sharpe against its
own eighteen trials: **0.0005**.

### The inversion is the most useful result in the project

INTC/AMD never looked convincing. R-squared 0.07, five mean crossings in thirty-five
years, a best-of-eighteen Sharpe of +0.14 with an 80% drawdown — anyone would have been
suspicious. **KO/PEP looks convincing on every in-sample measure and fails harder.**

> A reviewer shown only the upper panel of `ext_kopep_pipeline.png` would fund it.

That is a sharper statement of the whole exercise than INTC/AMD could ever have made on
its own. The negative result on the study pair can be dismissed as a bad pair chosen
badly. The negative result on the control cannot: it is the canonical textbook pair, the
in-sample evidence is overwhelming by any normal standard, and it still does not survive
contact with data it was not fitted on.

### The gate survived being overridden

The 15:45 prediction held **2 of 2**: in-sample above +0.1402, out-of-sample below +0.5.
So the criterion I nearly abandoned was right. A 380-day half-life is not harvestable by
a 60-to-250-day z-score — the signal enters and exits several times inside a single
reversion, and 5 bps on the resulting turnover takes what is left. **Refusing to backtest
on that basis was the correct call, and overriding it confirmed the call rather than
overturning it.** Had KO/PEP cleared +0.5 I was committed to concluding the half-life
criterion was miscalibrated; it did not, so the criterion stands.

### Separation held

KO/PEP has its own lock, its own `is_freeze_kopep`, its own `oos_unlock_kopep` and its
own eighteen trials under `IS_KOPEP`. The INTC/AMD access count is **unchanged at three**
and its Deflated Sharpe still discounts **18, not 36**. A different pair is a different
hypothesis, and nothing in this section could have been selected as the INTC/AMD result,
which was frozen at 10:17:50 before any of it existed.

The KO/PEP rows were deleted once and the pipeline re-run after a cosmetic label fix, so
the count reads 18 rather than 36 for 18 distinct configurations. Logged as
`kopep_registry_clean`, on the same reasoning as the 10:17 registry reset.

---

## 22. Why KO/PEP collapsed: the legs held, the level stopped standing still

![Every short-window diagnostic says the pair is fine. Only the long-run test catches it.](outputs/figures/ext_kopep_diagnosis.png)

*Every short-window diagnostic says the pair is fine. Only the long-run test catches it.*


The question section 21 left open, answered. Thresholds declared at 15:55 before
computing; all diagnostics use the in-sample beta unchanged.

| | in-sample | out-of-sample |
|---|---|---|
| Local half-life (250-day windows) | 23 days | **35 days** |
| Whole-period half-life | 380 days | **infinite** |
| **Net drift of the level** | **-0.009 sd/yr** | **+0.141 sd/yr** |
| Refit beta | 1.0170 | 0.9377 (7.8% drift) |
| Refit R-squared | 0.9724 | 0.8116 |
| Whole-period ADF p | 0.2108 | **0.9875** |

### The answer

**Both effects are present and they are not the same size.**

Local reversion slowed by **56%**, from 23 to 35 days on 250-day windows. Real, but
modest — and the signal holds a position for 20 to 30 days, so it is still operating on
roughly the right timescale.

The long-run anchoring did not slow. **It went away.** In-sample the spread ended where
it started, drifting a net **-0.009 sd per year** across thirty-five years, which is what
cointegration looks like from the outside. Out-of-sample it walked away at **+0.141 sd
per year**, and whole-period ADF p went from 0.21 to 0.99.

**The magnitudes say which dominates.** Over 11.7 years a drift of 0.141 sd/yr carries
the level **1.7 standard deviations** — comparable to the 2.0 sd entry threshold itself.
A strategy that fades deviations from a rolling mean is then systematically positioned
against the direction the level is travelling. A 56% slower local clock does not turn
+0.69 into -0.43. A level that walks past your entry band does.

Meanwhile the legs themselves are fine: beta drifted 7.8% and refit R-squared is still
0.81. **The pair still co-moves. It just stopped being tethered.**

### The discriminator I wrote was ambiguous, and that is the methodological finding

The 15:55 amendment said "half-life" without saying *which* half-life. Measured on short
windows it barely moved; measured over the whole period it went to infinity. Those point
to different verdicts, and the word was doing two jobs at once. The drift measurement
that settles it **was added after seeing the conflict, not declared in advance** — noted
here rather than presented as though it had been planned.

That is worth more than the KO/PEP result itself. Pre-registering a discriminator is the
right instinct; it does not protect you if the quantity you pre-registered is ambiguous
on exactly the axis that turns out to matter. A spread can revert fast to where it has
recently been while never returning to where it started, and a single number called
"half-life" cannot distinguish those.

**The 15:55 prediction of (b) with a component of (c) was wrong on both counts.** The
long-run relationship broke, which is (a); and the in-sample performance is explained by
that rather than being unreal, so there is no (c) component.

### What it means for the project as a whole

This is the cleanest statement the day produced of *why* pairs trading is hard. The
usual failure story is "the relationship broke", which sounds like a company event you
could have seen coming. What actually happened to KO and PEP is subtler and far more
common: nothing visibly broke, the two stocks still move together, and the spread still
oscillates — but the level it oscillates around quietly stopped being a constant. Every
diagnostic that looks at short windows says the pair is fine. Only the long-run test
catches it, and the long-run test is exactly the one that needs decades of data to have
any power.

---

## 17. What I would do with more time

1. **Pre-register the regime filter and test it on fresh data.** Phase 3 found a strong,
   robust in-sample association between recent stationarity and performance (+0.768
   Sharpe gap, positive in 4 of 4 decades, stronger when trimmed). It was not
   pre-registered, and building it after seeing that table is the move this exercise
   exists to catch. It is the most promising thing here, and the right way to pursue it
   is a new pre-registration and a period nobody has looked at.
2. **A pair where the question can be answered at all.** INTC/AMD is not cointegrated, so
   every negative result is about this pair rather than about the method. Repeating the
   pipeline on KO/PEP would show whether the machinery finds cointegration when it
   exists, turning "the strategy failed" into "the strategy failed *and here is the
   method working elsewhere*".
3. **Engle-Granger critical values.** The ADF p-values here are optimistic, because beta
   was estimated on the same data whose residual is tested. The correct critical values
   are more demanding. It would not change the conclusion — 0.944 is nowhere near any
   threshold — but the current numbers are formally wrong, and the writeup says so.
4. **A borrow fee in the cost model.** 5 bps one-way ignores the cost of shorting, which
   for AMD over parts of this period was material. Every net figure here is optimistic.
5. **Fix condition (2).** Replace a sign test with a magnitude threshold — or drop it for
   the bootstrap comparison that Phase 5 already does properly.
