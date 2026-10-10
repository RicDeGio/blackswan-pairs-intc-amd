# AI usage disclosure

Written live, one entry per work block, not reconstructed at the end of the day.
Timestamps are CEST. The assistant was Claude Opus (Claude Code, desktop app).

Supporting files the assistant produced that did **not** end up in the pipeline are
kept as-is in `ai_artifacts/` rather than deleted.

---

## Summary paragraph

*(written at the end of the day — placeholder, do not submit as-is)*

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

### 10:00�10:25 � Data quality audit (my call, not its idea)

**Why.** It had started Phase 2 straight after the EDA. I stopped it and asked for a
proper data integrity audit first � gaps, duplicates, nonsensical values � because every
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
  �2% tolerance was too loose for an exact corporate action; tightened to �0.3%.
- *45 days where both legs closed exactly unchanged.* Real, and not a defect: 34 fall in
  the 1980s, 8 in the 1990s, 3 after 2000 � the signature of fractional pricing before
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

---

> **Note to self, not for the reviewer:** this section is the one the brief singles out
> ("what you checked yourself, and where you overrode or corrected it"). Entries here
> have to be real. When the assistant gets something wrong today — a sign error, a
> misread of the brief, a default I disagree with — write it down *at that moment*,
> including what the wrong version was. Delete this note before submitting.
