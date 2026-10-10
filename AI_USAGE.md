# AI usage disclosure

Written live, one entry per work block, not reconstructed at the end of the day.
Timestamps are CEST. The assistant was Claude Opus (Claude Code, desktop app).

**On supporting files.** There is no side folder of discarded AI output, because nothing
was discarded. Essentially every file in this repository was written by the assistant
under my direction, and the **git history is the complete record** — twenty-two commits
including the versions that were wrong and the commits that corrected them. That is a
stronger disclosure than a folder of leftovers: `git log -p` shows the log-axis bug that
stretched a chart to 1e84, the pandas upgrade that broke the environment, the untested
walk-forward claim and its retraction. The only exception is
`outputs/_prior_toolkit/`, which holds smoke-test output from a generic toolkit the
assistant and I built in an earlier session, before this task was known; it is kept
rather than deleted and is not part of any phase.

---

## Summary

I used Claude Opus as a pair, not as a code generator. I set every decision that could
bias a result — the pair, the split date, the eighteen-configuration grid, the selection
rule, the regime definition, the four short-interest tests — and wrote each of them into
`PREREGISTRATION.md` before the matching computation. The assistant implemented, and
argued back on method where it had a case.

**What it contributed that I kept.** The strongest was its argument for framing the
Phase 5 bootstrap as a null-hypothesis test rather than a robustness check: an
Ornstein-Uhlenbeck process calibrated on the historical spread assumes the mean reversion
under test, while a joint block bootstrap destroys long-run cointegration and keeps
everything else, so it yields a p-value. Its second good call was to mirror the *whole
selection procedure* on each synthetic path rather than only the frozen configuration —
comparing a hand-picked winner against a null that was not allowed to pick a winner is
exactly the comparison that makes overfitted strategies look significant. That test is
what settled condition (3).

**What I caught that it missed.** The one that mattered: it had sequenced Phase 4 before
the out-of-sample unlock, following the brief's numbering. The Nasdaq short-interest
window is a rolling twelve months that sits entirely inside the withheld period, so
analysing it first would have been a back-door look while the registry still read zero
unlocks. The lock stops you calling the locked function; it does not stop you reaching
the same data through another source. I also stopped it from running the data-quality
audit through the locked loader, which would have spent the unlock on a mechanical check,
and caught its tests writing fake `oos_unlock` rows into the real registry — the one file
whose entire purpose is to be trustworthy.

**Where it was wrong.** Three times on chart-library edge cases that only surfaced on
rendering, including one that silently flattened a price chart; once on an environment
upgrade that broke a working install; and once on substance — it asserted in the
out-of-sample report that a walk-forward would have rejected the signal in 1995. That was
a guess. I had it run the walk-forward, which refuted it (the stop year is 2025), and the
correction is in the script that made the claim rather than quietly dropped.

**What I verified by hand.** R² = 0.0699 re-derived independently from
corr(log INTC, log AMD) = 0.2645 rather than taken from the regression output; the pair
checkpoint cross-checked against a separately downloaded cache (5,477 overlapping days,
maximum relative difference 0.000%); the AMD October 2002 crash confirmed as a profit
warning rather than an unadjusted split; the unchanged-close days quantified as a
pre-decimalisation artefact rather than argued about. When the bootstrap null came back
centred at +0.10 instead of zero and the first write-up merely reported the number, I
sent it back to find the mechanism — the spread's −0.031 daily autocorrelation — which
turned out to be the sharpest finding in that phase.

The running log below was written as the day went, one entry per block, not reconstructed
at the end.

---

## Running log

### 09:00–09:45 — Setup and pre-registration

**Starting point.** I came in with a toolkit (`bsq/`, ~2.7k lines: backtest engine with
`lag=1` by default, walk-forward, parameter sweeps, block bootstrap, PSR and Deflated
Sharpe, plots, reporting) that I had built with the assistant in a prior session, before
the task was known. It is generic cross-sectional machinery; nothing in it was written
for pairs trading.

**What I asked it to do.** Read both briefs, summarise the requirements, and propose a
plan for the 12 hours and a split of work between us.

**What it proposed and I accepted.**
- INTC/AMD over KO/PEP and XOM/CVX, on the grounds that it is the only suggested pair
  where the Phase 4 short-interest source covers both legs.
- Phase 3 medium option (rolling beta + rolling ADF) over the simple rolling-correlation
  option, because return correlation can stay high while the level relationship breaks.
- Phase 5 block bootstrap framed as a **null-hypothesis test** rather than a robustness
  check: the bootstrap destroys long-run cointegration, so the distribution of Sharpe
  across paths is a null distribution and yields an empirical p-value. The argument it
  gave against the OU option — that calibrating OU on the historical spread assumes the
  mean reversion being tested — is the reason I picked bootstrap, and I agree with it.
- A pre-registration file and a code-level out-of-sample lock, written before any data
  was loaded.

**What I checked myself.** Before accepting the pair recommendation I had it call the
Nasdaq endpoint for all four candidate tickers and show me the raw row counts, rather
than taking the brief's claim on trust: AMD 24, INTC 24, PEP 24, KO 0. The recommendation
rests on a result I saw, not on an assertion.

**Where it went wrong, and the cost.** Asked to add `pytest`/`ruff` as dev dependencies,
it ran `uv add --dev pytest ruff mypy`, which re-resolved the whole dependency set and
silently upgraded pandas 2.3.3 → 3.0.6. That broke a working environment two ways at
once: the new compiled extensions are blocked by Windows Smart App Control on this
machine (`ImportError: DLL load failed ... criterio di controllo dell'applicazione`), and
pandas 3.0 is a major release the existing toolkit was never written against. It then
spent a wrong diagnosis on it first — assuming mark-of-the-web and trying `Unblock-File`,
which found zero marked files and fixed nothing — before identifying the version bump as
the cause. Cost about 8 minutes. Resolved by pinning `pandas==2.3.3` from the uv cache.
The lesson applied for the rest of the day: no unpinned `uv add` on a working env.

**Where I overrode it.** It wrote tests for the out-of-sample lock that called the real
`registry` module, so running the test suite appended three fake `oos_unlock` rows to
`outputs/experiments.sqlite` — the one file whose whole purpose is to be trustworthy
evidence of when the OOS period was first touched. Caught it on the first green run,
had the registry path monkeypatched to a tmp database in an autouse fixture, and deleted
the polluted database. Verified afterwards that the real registry reads 0 unlock events
and 0 trials.

### 09:45–09:57 — Phase 1, data and EDA

**What I asked it to do.** Fetch the full history, sanity-check it, and build the Phase 1
exhibits.

**A decision it made that I kept.** It proposed running Phase 1 on in-sample data only,
on the grounds that the brief's invitation to look at the drift "over the decades" would
otherwise mean looking at the period reserved for out-of-sample testing. Descriptive
looking is not tuning, but it is still looking, and the cost of abstaining is zero. The
full-sample exhibits get produced after the unlock.

**Where it went wrong.** The first render of the three-panel figure had panel one's
y-axis running to 1e84, with both price lines flattened to nothing at the bottom. Cause:
Plotly interprets annotation y-coordinates on a log axis as the exponent, so the direct
label it placed at `y=19800` was positioned at `10**19800` and dragged the axis range
with it. It had not noticed; the bug surfaced because the figure was rendered to PNG and
looked at, not because anything failed. Fixed by converting in the helper, and covered by
a regression test (`tests/test_figures.py`) so the trap cannot reopen silently.

**What I checked myself.** Screened for stock-split artefacts before trusting any
correlation: zero days with a move beyond ±40% on either leg across 8,776 return
observations, so the adjusted series has no obvious unadjusted-split breaks. Checked that
the decade table's day counts sum to the total return count, and that the in-sample and
out-of-sample slices partition the sample exactly.

**Lesson carried forward.** Every figure gets rendered and looked at before it counts as
done. The palette validator passes on colour and says nothing about geometry.

### 10:00-10:25 - Data quality audit (my call, not its idea)

**Why.** It had started Phase 2 straight after the EDA. I stopped it and asked for a
proper data integrity audit first - gaps, duplicates, nonsensical values - because every
number in Phases 2 to 5 rests on these 11,737 rows and I did not want to find a defect
in the out-of-sample years after unlocking.

**A design decision I pushed back on.** Its audit initially ran through the locked
loader, which would have consumed the out-of-sample unlock for a mechanical check. I had
it read the checkpoint file directly instead and log a separate `data_quality_scan`
event, so the registry distinguishes "looked at the data's integrity" from "looked at the
data's performance". The audit is explicit that it computes no spread, signal or
performance statistic on the out-of-sample period.

**What the first pass flagged, and how it resolved.** Two items, both investigated rather
than waved through:

- *AMD 2002-10-03, ratio 0.676, flagged as a possible unadjusted 3:2 split.* False
  positive. An exact 3:2 is 0.6667, so the observed value is 1.4% off, and a split
  produces a one-day step followed by normal behaviour, whereas AMD kept falling (-3.3%,
  -8.8%) over the following sessions. It is the Q3 2002 profit warning. The detector's
  +/-2% tolerance was too loose for an exact corporate action; tightened to +/-0.3%.
- *45 days where both legs closed exactly unchanged.* Real, and not a defect: 34 fall in
  the 1980s, 8 in the 1990s, 3 after 2000 - the signature of fractional pricing before
  decimalisation in 2001. I asked for this to be quantified rather than argued: the
  smallest price step in the 1980s is 0.21% of the mean price for INTC against a 2.86%
  daily standard deviation, a ratio of 1:14, so quantisation cannot drive a z-score
  signal. Left the sample at the pre-registered full history.

**What I checked myself.** The pair checkpoint against the 597-ticker cache downloaded on
a different day through a different code path: 5,477 overlapping days, maximum relative
difference 0.000%. Same ultimate source, so this does not prove the prices are right, but
it rules out corruption on either download. Also confirmed the only multi-week gap is
2001-09-10 to 2001-09-17, which is the week the exchanges were closed after 9/11.

Final state: 21 checks, 0 flagged.

### 10:35-10:40 - I reordered the phases, and caught a leak it had missed

**What I changed.** It was about to unlock the out-of-sample period and then do Phases 4
and 5. I reordered both:

- **Phase 5 before the unlock.** The block bootstrap resamples in-sample returns only, so
  it needs nothing withheld and settles pre-registered condition (3) without spending the
  unlock. It had sequenced it after purely because the brief numbers it fifth.
- **Phase 4 after the unlock.** This is the one that matters. The Nasdaq short-interest
  source covers a rolling twelve months - roughly October 2025 to September 2026 - which
  sits *entirely inside* the out-of-sample window. Analysing short interest against the
  spread requires computing the spread over that period, so doing Phase 4 before the
  unlock would have been a back-door look at the withheld data while the registry still
  read zero unlocks. It had not flagged this, and agreed immediately when I pointed it
  out. The reordering and the reasoning are now in a pre-registration amendment.

The lock stops you calling the locked function. It does not stop you reaching the same
data through a different source, and that is the failure mode I had to catch by hand.

**What I checked myself.** Re-derived R-squared = 0.0699 independently from
corr(log INTC, log AMD) = 0.2645 rather than taking the regression output on trust, and
satisfied myself about the difference between correlation and cointegration: the legs
co-move over short horizons (rolling R-squared reaches 0.95) while having no stable
long-run level relationship, which is the textbook spurious-level-regression setup.

### 10:40-12:40 - Phase 5

**A design decision it argued for and I accepted.** It proposed two bootstrap tests
rather than one: the frozen configuration alone, and the entire procedure mirrored on
each synthetic path (re-fit beta, run all eighteen, keep the best). Its argument was
that comparing a hand-picked winner against a null that was not allowed to pick a winner
is the comparison that makes overfitted strategies look significant. That is right, and
Test B is what settles condition (3). Both declared before running.

**It wrote a prediction and got it wrong again.** At 10:40 it put p between 0.3 and 0.6
in the pre-registration. It came out at 0.708. Reported as wrong, like the Phase 3 one.

**Where it went wrong mechanically.** The first run completed the whole 1000-path
computation and then crashed rendering the figure, on a Plotly axis reference
(`yref="y1 domain"`, which Plotly spells `"y domain"` on the first subplot). Same class
of mistake as the Phase 1 log-axis bug: chart-library edge cases it does not know until
it renders. It replaced the domain reference with a position computed from the histogram
counts, which cannot fail that way. I also had it checkpoint the null arrays afterwards,
so the next cosmetic fix did not cost another two-minute resample.

**A diagnostic I asked for.** The null distribution came back centred at +0.10 Sharpe
rather than at zero, and its first write-up did not explain why. A mean-reversion
strategy on structureless data should earn nothing. I asked it to find the mechanism
rather than note the number: the daily change in the spread has lag-1 autocorrelation
-0.031 while both legs are individually *positively* autocorrelated, so the spread
reverts day to day and wanders decade to decade. Ten-day blocks preserve the first and
destroy the second. That is the sharpest result in the phase and it was not in the
output until I pushed for it.

### 12:45-13:20 - The out-of-sample run

**A guard of its own design that fired on it.** Its script asserted exactly one
`oos_unlock` event. Re-running it to add a decade table tripped that assert, which is the
guard working. It then proposed suppressing the second unlock; I rejected that. A re-run
cannot un-see the data, and hiding an access from the file whose job is to record
accesses defeats the file. It rewrote the check to assert the thing that actually matters
— that the **first** unlock came after the freeze, which it did by three hours — and to
log re-runs explicitly. The period ended up accessed three times, all recorded.

**What I noticed in the figure that the numbers hid.** The in-sample equity curve rises
to 6.4x by 1990 and then grinds down for twenty-five years. The aggregate +0.1402 Sharpe
said nothing about that. I asked for the decade decomposition: 1980-89 Sharpe +1.190,
1990-2014 Sharpe -0.201 at -77.7%. The signal had already failed for a quarter-century
*inside* the training period. That reframed the whole conclusion from "it broke
out-of-sample" to "the single-split design could never have shown this", and it came from
looking at a picture, not from a table.

### 13:30-13:40 - Phase 4

**What I insisted on before any number.** With 24 fortnightly observations and a dozen
defensible pairings, something was going to clear p<0.05 by chance. I had the four tests
and the Bonferroni threshold written into the pre-registration first, and the power
calculation stated *before* looking: at n=23 the smallest resolvable correlation is 0.404.
That sentence had to be fixed in advance precisely so it could not be softened afterwards.

**Where I corrected its alignment.** Its first draft of the tradeable test aligned short
interest on the settlement date. Short interest is published about eight business days
after it settles — more than half a fortnight on this series — so that would have been
look-ahead, and it would have reported r = +0.454 as a tradeable signal. Aligned properly
on the publication date the association falls to +0.263 and loses significance, which is
the actual finding: short sellers respond to a dislocation rather than anticipate it.

### 13:50-14:30 - Sensitivity and the walk-forward extension

**My call, prompted by re-reading the brief.** I had it audit our work against the brief
line by line rather than trust either of our memories. That surfaced the real gap: the
third validation bullet asks about *small* parameter changes, and our declared grid
stepped 0.5 in entry and 60/120/250 in window. The fine 609-cell scan came out of that
audit, and produced the clearest number in the project — an in-sample/out-of-sample
surface correlation of -0.220, meaning no point on that surface could have been chosen
well.

**Where it overstated and I made it hedge.** Its first reading of that -0.220 was that
the parameters "carried some information". That is wrong twice over: a negative
correlation is not useful information in the ordinary sense, and the 609 cells are not
independent — neighbouring configurations share most of their trades, so the effective
sample is far below 609 and the standard error far larger. It now says "no usable
relationship" and states the dependence caveat.

**A failure mode I made it fix properly.** A transient export failure silently shipped a
figure as HTML with no PNG, swallowed at debug level. A missing figure in a deliverable
is worse than a noisy build, so `figures.save()` now retries once and warns loudly. In
the same spirit, after the third Plotly axis-reference crash I made it stop patching
inline and write a named helper with regression tests.

### 15:25-15:40 - The optional extensions

**My brief to it, not its plan.** I set the order and the constraints: KO/PEP first as a
*method control* explicitly not as a search for a pair that works; Kalman second only if
the first was closed; basket third only if real time remained. I also required a written
prediction in the pre-registration before each, and a gate decided in advance for whether
KO/PEP would get a backtest at all. It followed that and did not try to widen the scope.

**Two corrections I made it do first.** The Phase 5 figure said "1000 paths" while every
number came from the 608 usable ones; I had it align the caption and, more importantly,
explain the 392 exclusions as evidence rather than bookkeeping - on 39% of noise paths
the procedure cannot even fit a positive hedge ratio. And I made it name the extensions
it was *not* running with reasons on the merits, because "no time" reads as an excuse
where "a basket presumes a two-asset spread worth widening, and there is none" is an
argument.

**Where it marked its own homework.** The Kalman prediction had three parts and the first
implementation checked only the in-sample one, printing "held" when the out-of-sample
part had failed (+0.190 against a predicted "at or below zero"). That is exactly the
failure mode the whole project is about, and I had it score each part separately and
report 2 of 3 as a failure. I also made it state the context before anyone reads the
+0.190 as a win: one standard error on a Sharpe over that window is 0.29, and the two
samples disagree about the *sign*.

**Something it got right that I would have missed.** When the canonical Kalman
formulation opened zero positions, my first instinct was that it was broken. It was not:
the observation variance of 2.78, inherited from R-squared 0.07, means the filter's own
forecast variance declares every deviation to be inside expected noise. It declines to
trade a pair with no relationship, which is better behaviour than the rolling-window
version managed. It identified that before I did.

**What I checked.** That the KO/PEP control ran on the window *matched* to INTC/AMD
rather than its own longer history, so the pair is the only variable - it had initially
reached for all 13,703 rows. And that the extension runs are tagged separately in the
registry so the INTC/AMD trial count stays 18; the reasoning for why a different pair is
not a further attempt at the same hypothesis is written out in the writeup rather than
left implicit.

### 15:45-15:55 - Overriding my own gate

**I told it to run the KO/PEP backtest even though the gate I had set said no.** It
flagged the conflict before writing any code rather than just complying, which is what I
wanted: the gate failed on both conditions, so running it anyway changes what the result
means. We handled it the same way as everything else - an amendment that says plainly
that the gate said no and I overrode it, plus a restated purpose. The question stopped
being "is KO/PEP profitable" and became "was my gate's logic right", which is a test of
the method rather than a search for a strategy.

**What I required of the override.** Its own lock, its own freeze event and its own
unlock event, so the INTC/AMD access count could not be inflated by a control study. It
added a `study` parameter to the lock for that, with tests. The study pair's count stayed
at three, which it would not have done if we had reused the same event kind.

**The result justified the detour and I did not expect it to.** KO/PEP in-sample is
+543% at Sharpe 0.69 with all eighteen configurations positive; out-of-sample it is
-24.9% at -0.43, worse than the pair that never looked convincing. That inversion is a
stronger argument than anything INTC/AMD produced alone, and it only exists because the
gate got overridden - which is worth noting, since the gate was also right.

**Registry hygiene I insisted on.** After a cosmetic figure fix the pipeline needed
re-running, which would have left 36 rows for 18 configurations. I had it delete the
KO/PEP rows and re-run once cleanly, then log an event saying it had done so - the same
treatment as the 10:17 reset. The INTC/AMD rows were never touched.

### 14:40-15:00 - Deliverables

Writeup, README and this disclosure. I kept the writeup to half a page as the brief asks;
the detail lives in `FINDINGS.md`, which was also written as the day went rather than
assembled at the end. I had it move the earlier toolkit's smoke-test output into
`outputs/_prior_toolkit/` so a reader opening `outputs/figures/` sees only this project's
phases, and say in the README which modules predate the task.
