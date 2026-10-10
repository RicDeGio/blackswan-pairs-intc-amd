# INTC / AMD — what I did, and what it showed

**Phases 1–5 complete, plus the walk-forward extension.** 19 backtests on real data: the
18 configurations declared before a price was loaded, and one out-of-sample confirmation
run. Every one is a row in `outputs/experiments.sqlite`.

## Result

There is no tradeable spread here, and the validation says so three ways.

| Pre-registered condition | Outcome |
|---|---|
| (1) Out-of-sample net Sharpe > 0.5 | **NOT MET** — −0.0175, against +0.1402 in-sample |
| (2) Median in-sample Sharpe across all 18 > 0 | passes at +0.0284 — **my criterion was badly written** |
| (3) Bootstrap null p < 0.05 | **NOT MET** — p = 0.708 |

The fitted spread gives ADF p = 0.944 against 0.944 for the naive β=1 ratio, so the
regression bought nothing; it crosses its own mean 5 times in 35 years; only 41 of 828
rolling windows reject a unit root — 5.0%, exactly the rate chance produces. In-sample,
**INTC multiplies by 153 while AMD loses 15%**. There is no level relationship to trade.

Three things I would have missed by stopping at the headline number:

- **The in-sample "success" was one decade.** 1980–89 Sharpe +1.190; 1990–2014 Sharpe
  −0.201 at −77.7%. The signal had already failed for 25 years *inside* the training
  period, and a single split cannot show that.
- **Running the whole procedure on noise beats the real data.** Bootstrap paths that keep
  correlation and volatility clustering but destroy cointegration give a median
  best-of-18 Sharpe of +0.2228 against the realised +0.1402. Searching 18 configurations
  is worth a free +0.12 of Sharpe on data containing nothing.
- **No point on the parameter surface could have been chosen well.** Across 609 fine-grid
  settings the in-sample and out-of-sample Sharpe surfaces correlate **−0.220**, and the
  in-sample Sharpe halves within *one* grid step of the chosen point.

## Method choices

**Pair: INTC/AMD**, fixed a priori on the only non-performance criterion available — the
Phase 4 source covers both legs (verified, 24 settlements each, 0 for KO) — with no
spread diagnostic run on any candidate first. **Phase 3: medium** (rolling β + rolling
ADF), because return correlation can stay high while the *level* relationship breaks,
which is this pair's actual failure mode; β ranged −0.447 to +1.004 and was negative in
17% of windows. **Phase 5: joint block bootstrap as a null-hypothesis test** — an OU
process calibrated on the historical spread assumes the reversion under test, while the
bootstrap destroys cointegration and keeps the rest, yielding a p-value. **Extension:
walk-forward**, which refuted this project's own untested claim that a walk-forward would
have caught the failure in 1995 (it adapts rather than dying; the stop year is 2025).

## Honesty notes

Six predictions written before the matching computation: two correct, two wrong, two
partial (`FINDINGS.md §15`). The out-of-sample period was accessed three times — once for
the run, twice to regenerate report text with no parameter changed — all logged. The
registry was reset once after a crash, itself an event. **Condition (2) passes and should
not count:** I wrote a sign test with no magnitude, and +0.03 over 35 years is
indistinguishable from zero. Discovering that by having it *pass* is the most useful
thing the pre-registration did. The lock is a speed bump, not a sandbox: `load_pair()`
returns the full history, so what it provides is evidence, not proof. Four deviations in
`FINDINGS.md §16`.

## Extensions: what I ran, and what I deliberately did not

The brief allows section 6 only once the core is solid, so the order was core first,
extensions after, and I ran the two that test something this study had already asserted
on weaker evidence.

**Ran — transaction costs and walk-forward.** Costs were in every backtest from the
first run, not bolted on. The walk-forward was chosen because the out-of-sample analysis
had claimed a walk-forward would have rejected the signal in 1995; running it refuted
that, and the retraction is in the script that made the claim.

**Ran — a second pair, KO/PEP, as a method control.** The most valuable hour of the day.
The INTC/AMD result alone cannot distinguish *this pair is not cointegrated* from *this
pipeline finds nothing anywhere*. Identical code, identical window, only the tickers
differ:

| | KO/PEP (control) | INTC/AMD (study) |
|---|---|---|
| R² | **0.9724** | 0.0699 |
| ADF p | **0.2108** | 0.9449 |
| Half-life | **380 days** | 14,277 days |
| Mean crossings | **113** | 5 |

The instrument separates them by 14×, 23× and 37×, so **INTC/AMD's negative result is a
property of INTC/AMD.** A gate fixed in advance — ADF p < 0.05 *and* half-life < 252 days
— failed on both, so no backtest followed; that was the pre-registered outcome, not a
gap. The more interesting half: **even the textbook pair does not clear a 5%
stationarity test over 35 years.** Calling KO/PEP "the pair that works" would have been
wrong; it is the pair that works *better*.

**Ran — Kalman filter.** Static β never updates, the walk-forward updated annually, the
Kalman updates daily — the same question at three frequencies.

| | in-sample | out-of-sample |
|---|---|---|
| static OLS | +0.1402 | −0.0175 |
| Kalman + 60d z | +0.0381 | **+0.1902** |
| Kalman + own forecast sd | never opens a position | — |

My prediction scored 2 of 3 and therefore **did not hold**: I said out-of-sample would be
at or below zero and it came in at +0.190. Context before anyone reads into it — one
standard error on a Sharpe over 11.7 years is about 0.29, and the two samples disagree
about the *sign* of the improvement. Two samples disagreeing on sign is what noise looks
like. The canonical formulation never trading is itself a result: with observation
variance 2.78 inherited from R² = 0.07, the filter's own forecast variance says every
deviation is inside expected noise, so it declines to trade a pair with no relationship.

**Not run — a basket of 3+ assets. Time was available; I skipped it on the merits.** At
15:40 with hours left I chose not to, because widening a spread presumes a two-asset
spread worth widening. With ADF p = 0.944 there is none, so a basket would quietly swap
in a different hypothesis while looking like an extension of this one — and whatever it
returned, I could not have attributed it to anything this study established. It is the
least informative of the four given what the core found, and padding the deliverable
with it would have worked against the thing the brief says it weighs most.

## With more time

Pre-register the Phase 3 regime filter — the one promising finding, a +0.768 Sharpe gap
positive in 4 of 4 decades — and test it on a period nobody has looked at. Re-run the
pipeline on KO/PEP, so a negative result attaches to the pair rather than the method. Use
Engle-Granger critical values, since β was fitted on the data its residual is tested on.
Add a borrow fee: every net figure here is optimistic.

---

*Detail: `FINDINGS.md`. Timestamped decisions: `PREREGISTRATION.md`. AI use:
`AI_USAGE.md`. Reproduction: `README.md`.*
