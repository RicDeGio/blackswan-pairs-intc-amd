# INTC / AMD — what I did, and what it showed

**Riccardo De Giorgio** · BlackSwanQuants take-home, returning contributors track · 2026-10-10

**Phases 1–5 complete, plus three extensions: costs and walk-forward, a Kalman filter,
and KO/PEP run as a method control and then through the full pipeline.** 19 backtests
drove the result — the 18 configurations declared before a price was loaded, and one
out-of-sample confirmation run. Every run in the project is a row in
`outputs/experiments.sqlite`.

## Result

There is no tradeable spread here, and the validation says so three ways.

| Pre-registered condition | Outcome |
|---|---|
| (1) Out-of-sample net Sharpe > 0.5 | **NOT MET** — −0.0175, against +0.1402 in-sample |
| (2) Median in-sample Sharpe across all 18 > 0 | passes at +0.0284 — **my criterion was badly written** |
| (3) Bootstrap null p < 0.05 | **NOT MET** — p = 0.708 |

The fitted spread gives ADF p = 0.944 against 0.944 for the naive β=1 ratio, so the
regression bought nothing; it crosses its own mean 5 times in 35 years; only 41 of 828
rolling windows reject a unit root, which is 5.0% — exactly the rate chance produces.
In-sample, **INTC multiplies by 153 while AMD loses 15%**: no level relationship to trade.

Four things I would have missed by stopping at the headline number:

- **The in-sample "success" was one decade.** 1980–89 Sharpe +1.190; 1990–2014 Sharpe
  −0.201 at −77.7%. The signal had failed for 25 years *inside* the training period, and
  a single split cannot show that.
- **The whole procedure run on noise beats the real data.** Bootstrap paths keeping
  correlation and volatility clustering but destroying cointegration give a median
  best-of-18 Sharpe of +0.2228 against the realised +0.1402. Searching 18 configurations
  is worth a free +0.12 of Sharpe on data containing nothing.
- **No point on the parameter surface could have been chosen well.** Across 609 fine-grid
  settings the in-sample and out-of-sample Sharpe surfaces correlate **−0.220**, and the
  in-sample Sharpe halves within *one* grid step of the chosen point.
- **The instrument is not the problem, and the better pair failed harder.** Identical
  code on KO/PEP gives R² 0.972 vs 0.070 and 113 mean crossings vs 5, so the negative
  result is a property of INTC/AMD. But given the full pipeline, KO/PEP returns
  **+543% in-sample at Sharpe +0.69 with 18 of 18 configurations positive**, and then
  **−24.9% out-of-sample at Sharpe −0.43** — worse than the pair that never looked
  convincing. *A reviewer shown only the in-sample panel would fund it.*
- **And the reason is not the one anyone reaches for.** KO and PEP still co-move: β
  drifted 7.8%, refit R² is 0.81, the spread still reverts locally in 35 days. What
  stopped is the *anchoring* — the level drifted +0.141 sd/year out-of-sample against
  −0.009 in-sample, carrying it 1.7 sd over the period, comparable to the 2.0 sd entry
  band. Nothing broke; the mean just stopped being a constant. **Every short-window
  diagnostic says the pair is fine.**

## Method choices

**Pair: INTC/AMD**, fixed a priori on the only non-performance criterion available — the
Phase 4 source covers both legs (verified: 24 settlements each, 0 for KO) — with no
spread diagnostic run on any candidate first. **Phase 3: medium** (rolling β + rolling
ADF) over rolling correlation, because return correlation can stay high while the *level*
relationship breaks, which is this pair's failure mode; β ranged −0.447 to +1.004 and was
negative in 17% of windows. **Phase 5: joint block bootstrap as a null-hypothesis test** —
an OU process calibrated on the historical spread assumes the reversion under test, while
the bootstrap destroys cointegration and keeps the rest, yielding a p-value.

**Extensions, chosen to test claims this study had already made on weaker evidence.**
The walk-forward refuted the out-of-sample script's own untested assertion that a
walk-forward would have caught the failure in 1995 (it adapts rather than dying; the stop
year is 2025). The Kalman filter asked the adaptation question a third time, at daily
frequency: in-sample +0.038 against static +0.140, out-of-sample +0.190 against −0.018 —
two samples disagreeing about the sign, which is what noise looks like.

**KO/PEP was run past a gate that said no, and that is recorded as an override.** I
pre-registered that no backtest would follow unless ADF p < 0.05 *and* half-life < 252
days; it got 0.2108 and 380 days. Running it anyway, at the user's direction, changed the
question from *is KO/PEP profitable* to *was my gate's logic right*. The prediction held
2 of 2 and the gate stands: a 380-day half-life cannot be harvested by a 60-to-250-day
z-score, because the signal enters and exits several times inside one reversion. Refusing
to backtest was the correct call; overriding it confirmed the call.

**Not run: a basket of 3+ assets.** Time was available; widening a spread presumes a
two-asset spread worth widening, and ADF p = 0.944 says there is none.

## Honesty notes

Eight predictions written before the matching computation; three held outright
(`FINDINGS.md §15`). **Condition (2) passes and should not count:** I wrote a sign test
with no magnitude, and +0.03 over 35 years is indistinguishable from zero — finding that
out by having it *pass* is the most useful thing the pre-registration did. The Kalman
verdict was self-serving on its first pass, scoring only the part of the prediction that
held; it now scores all three. Every re-run is in the log rather than tidied away: three
out-of-sample accesses (one real, two regenerating report text), one registry reset after
a crash, six KALMAN rows for two configurations. The lock is a speed bump, not a sandbox —
`load_pair()` returns the full history — so it provides evidence, not proof.

**Trial accounting.** The INTC/AMD Deflated Sharpe discounts **18** trials and is not
recomputed against the KO/PEP or Kalman runs: those are different hypotheses, and neither
could have been selected as the reported result, which was frozen at 10:17:50 and run
out-of-sample at 11:13:12, before either existed. KO/PEP has its own lock, freeze, unlock
and 18 trials; the study pair's access count stays at three.

## With more time

Pre-register the Phase 3 regime filter — the one promising finding, a +0.768 Sharpe gap
positive in 4 of 4 decades — and test it on a period nobody has looked at. Test whether
level drift is detectable *before* it costs you, since the KO/PEP diagnosis says that is
the thing to watch and every short-window measure missed it. Use Engle-Granger critical
values, since β was fitted on the data its residual is tested on. Add a borrow fee:
every net figure here is optimistic.

---

*Detail: `FINDINGS.md`. Timestamped decisions: `PREREGISTRATION.md`. AI use:
`AI_USAGE.md`. Reproduction: `README.md`.*
