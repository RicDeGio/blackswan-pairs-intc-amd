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

---

> **Note to self, not for the reviewer:** this section is the one the brief singles out
> ("what you checked yourself, and where you overrode or corrected it"). Entries here
> have to be real. When the assistant gets something wrong today — a sign error, a
> misread of the brief, a default I disagree with — write it down *at that moment*,
> including what the wrong version was. Delete this note before submitting.
