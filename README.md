# INTC / AMD — BlackSwanQuants take-home

**Riccardo De Giorgio** · 2026-10-10

A one-day pairs study on Intel and AMD. The short version is in
**[WRITEUP.md](WRITEUP.md)**; everything below is how to find and re-run it.

**Headline:** there is no tradeable spread in this pair. Out-of-sample net Sharpe
−0.0175 against +0.1402 in-sample, a bootstrap null p-value of 0.708, and an
in-sample/out-of-sample parameter-surface correlation of −0.220.

**And the sharper one:** the same pipeline on KO/PEP, the textbook cointegrated pair,
returns +543% in-sample at Sharpe +0.69 with 18 of 18 configurations positive — then
−24.9% out-of-sample. The better-looking pair failed harder.

---

## The three deliverables

| The brief asks for | It is here |
|---|---|
| **1.** A notebook or a small tidy folder of scripts, organised phase by phase | **[`scripts/`](scripts/)** — fifteen scripts, one per phase and nothing else, listed in run order in the table below. Their output is in [`outputs/`](outputs/): fifteen figures as PNG and interactive HTML, fourteen tables as markdown with CSVs beside them. |
| **2.** A short writeup: phases completed, method chosen where there was a choice and why, what you would do with more time | **[`WRITEUP.md`](WRITEUP.md)** — half a page, those three questions and nothing else. |
| **3.** AI usage disclosure, plus any files the assistant produced, left as-is | **[`AI_USAGE.md`](AI_USAGE.md)** — what I directed, what the assistant did unprompted, where it was wrong. Nothing was discarded: the git history is the full record, and [`_prior_session/`](_prior_session/) holds the material that predates the task. |

Four more documents sit underneath those, for anyone who wants to check rather than take
my word: **[`PREREGISTRATION.md`](PREREGISTRATION.md)** for every decision timestamped
before the matching computation, **[`FINDINGS.md`](FINDINGS.md)** for the long version
with all the figures inline, **[`GUIDELINES.md`](GUIDELINES.md)** for an honest accounting
against the programming guidelines including what was *not* followed, and
`outputs/experiments.sqlite` for the audit trail.

---

## Start here

| Read | For |
|---|---|
| **[WRITEUP.md](WRITEUP.md)** | half a page: what was done, what it showed, method choices |
| **[PREREGISTRATION.md](PREREGISTRATION.md)** | every decision, each timestamped *before* the matching computation |
| **[FINDINGS.md](FINDINGS.md)** | the long version, phase by phase, including deviations and the prediction record |
| **[AI_USAGE.md](AI_USAGE.md)** | how the AI assistant was used, checked and corrected |

---

## Run it

```bash
uv sync
```

**The data is already here.** `data/raw/` ships the pair histories, the short-interest
pull and the bootstrap nulls, so every script runs without touching the network. That is
deliberate for Phase 4: the Nasdaq endpoint serves a **rolling twelve months**, so
re-fetching it next month returns a different window and different numbers. The pickle
is the only thing that keeps those figures reproducible.

To re-fetch from scratch anyway:

```bash
.venv/Scripts/python.exe scripts/fetch_pair.py          # INTC/AMD, 1980-today
.venv/Scripts/python.exe scripts/fetch_pair.py KO PEP   # the control pair
```

Then, in order. Each script is standalone, prints its own numbers, and writes its
figures and tables:

| # | Script | Phase | Produces |
|---|---|---|---|
| 0 | `scripts/fetch_pair.py` | data | `data/raw/pair_INTC_AMD*.pkl` |
| 0 | `scripts/fetch_pair.py KO PEP` | data for the control | `data/raw/pair_KO_PEP*.pkl` |
| 0 | `scripts/data_quality.py` | data | `data_quality.md` — 21 integrity checks |
| 1 | `scripts/phase1_eda.py` | prices, ratio, correlation | `phase1_overview.*` |
| 2a | `scripts/phase2_spread.py` | hedge ratio, ADF, half-life | `phase2_spread.*` |
| 2b | `scripts/phase2_grid.py` | **the 18 declared configurations**, then freeze | `phase2_sensitivity.*`, `phase2_grid.md` |
| 5 | `scripts/phase5_bootstrap.py` | bootstrap null — runs *before* the unlock | `phase5_null.*` |
| 2c | `scripts/phase2_oos.py` | **unlocks out-of-sample**, runs the frozen config once | `phase2_oos.*` |
| 3 | `scripts/phase3_stability.py` | rolling β, rolling ADF, regimes | `phase3_stability.*` |
| 4 | `scripts/phase4_short_interest.py` | short interest — needs the unlock | `phase4_*.{html,png}` |
| — | `scripts/phase2_sensitivity.py` | fine parameter sensitivity, post-freeze | `phase2_sensitivity_fine.*` |
| — | `scripts/ext_walkforward.py` | extension: rolling walk-forward | `ext_walkforward.*` |
| — | `scripts/ext_kalman.py` | extension: time-varying hedge ratio | `ext_kalman.*` |
| — | `scripts/ext_control_kopep.py` | extension: KO/PEP method control | `ext_control_kopep.*` |
| — | `scripts/ext_kopep_pipeline.py` | extension: KO/PEP full pipeline, past a closed gate | `ext_kopep_pipeline.*` |
| — | `scripts/ext_kopep_diagnosis.py` | extension: why the control collapsed | `ext_kopep_diagnosis.*` |

**The order is not the brief's order, deliberately.** Phase 5 runs before the unlock
because the bootstrap only needs in-sample returns and settles one pre-registered
condition without spending the unlock. Phase 4 runs after it because the short-interest
source covers a rolling twelve months that falls entirely inside the withheld period —
running it earlier would have been a back-door look. Both moves are recorded in
`PREREGISTRATION.md` with the reasoning.

`phase2_grid.py` refuses to run if the registry already holds trials; delete
`outputs/experiments.sqlite` to start a clean record.

```bash
.venv/Scripts/python.exe -m pytest tests/ -q    # 69 tests
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m mypy bsq/pairs.py bsq/spread.py bsq/simulate.py     bsq/shortinterest.py bsq/kalman.py bsq/registry.py bsq/figures.py
```

All three also run in CI on every push (`.github/workflows/ci.yml`) and can be installed
as pre-commit hooks (`uv run pre-commit install`).

---

## Layout

```
PREREGISTRATION.md    decisions, fixed in advance, append-only amendments
WRITEUP.md            the half page
FINDINGS.md           the long version
AI_USAGE.md           AI disclosure
GUIDELINES.md         compliance with the programming guidelines, gaps included

bsq/
  pairs.py            pair loading, the in-sample/out-of-sample split, the LOCK
  spread.py           hedge ratio, spread, ADF, half-life, z-score, positions, weights
  simulate.py         joint block bootstrap used as a null generator
  shortinterest.py    Nasdaq short-interest client, publication lag, power calculation
  registry.py         append-only SQLite experiment log
  figures.py          Plotly house style, one validated palette
  backtest.py         vectorised engine: lag=1, costs on turnover   <- pre-existing
  metrics.py          Sharpe, PSR, Deflated Sharpe, drawdowns       <- pre-existing
  validate.py         walk-forward splits, sweeps, bootstrap        <- pre-existing
  data.py, plots.py, report.py, config.py                           <- pre-existing

scripts/              one per phase, in the table above - nothing else
tests/                69 tests
outputs/
  figures/            11 figures, HTML (interactive) + PNG
  tables/             10 markdown tables, with CSVs beside them
  experiments.sqlite  THE AUDIT TRAIL - see below
_prior_session/       everything predating the task, kept not deleted - see its README
data/raw/             the checkpoints this study depends on, tracked on purpose
                      (the 160 MB generic ticker cache is not)
```

The modules marked *pre-existing* are a generic cross-sectional toolkit built in an
earlier session, before this task was known. Nothing in it was written for pairs trading;
`pairs.py`, `spread.py`, `simulate.py`, `shortinterest.py`, `kalman.py`, `registry.py`
and `figures.py` are this project. The pre-existing modules are held to a looser lint
standard, and `pyproject.toml` says which and why. Everything else that predates the
task — preparation notes, a template notebook, the toolkit's smoke test and its
outputs — sits in `_prior_session/` with its own README, kept rather than deleted but
out of the way.

---

## The audit trail

`outputs/experiments.sqlite` is the point of the whole structure. Open it with no setup:

```bash
sqlite3 outputs/experiments.sqlite "select sample, count(*) from trials group by sample"
sqlite3 outputs/experiments.sqlite "select ts_utc, kind from events order by id"
```

It holds **19 trials** — the 18 declared configurations, all in-sample, plus one
out-of-sample confirmation run — and an event log of every irreversible step:

```
08:17:27 UTC  registry_reset          reset once after a crash, with the reason
08:17:38 UTC  data_quality_scan       integrity checks, no performance statistic
08:17:50 UTC  is_freeze               entry 1.5 / exit 0.5 / window 60, beta 0.693889
11:13:12 UTC  oos_unlock              first contact with the withheld period
11:15:11 UTC  oos_unlock              re-run, no parameter changed
12:10-12:16   sensitivity_scan        1,218 post-freeze runs, not selection trials
12:27-12:28   walkforward_extension   29 folds
12:29:02 UTC  oos_unlock              re-run to correct a claim, no parameter changed
13:29:46 UTC  method_control          KO/PEP diagnostic; gate closed
13:50-13:51   is_freeze_kopep         the control's own freeze
              oos_unlock_kopep        the control's own unlock, separate by design
```

The control study carries its own event kinds so the study pair's access count stays at
three. A second study sharing `oos_unlock` would have made the one number the whole
design exists to support unreadable.

**The freeze precedes the first unlock by three hours.** That is the claim the whole
design exists to make checkable, and it is checkable by anyone with the file rather than
asserted in prose.

`pairs.out_of_sample()` raises `OutOfSampleLockedError` unless unlocked explicitly with a
stated reason, and every unlock appends a row. It is a speed bump rather than a sandbox —
`load_pair()` returns the full history and only the out-of-sample slice is guarded — so
what it provides is evidence, not proof. `FINDINGS.md §16` says so plainly, along with
the three other deviations from the declared plan.

---

## Data

Daily close from Yahoo Finance via `yfinance`, adjusted for splits **and dividends** —
INTC paid a dividend for most of the sample and AMD never has, so on unadjusted prices
the hedge ratio would absorb a cash flow instead of a price relationship.

**11,737 observations, 1980-03-17 to 2026-10-09**, no missing day on either leg. The
pre-registered split at 2015-01-01 lands at 74.8% / 25.2%.

21 integrity checks pass. Two first-pass flags were investigated rather than waved
through — AMD's −32.4% day in October 2002 is the Q3 profit warning, not an unadjusted
3:2 split, and the 45 unchanged-close days are pre-decimalisation fractional pricing.
Cross-checked against a separately downloaded cache: 5,477 overlapping days, maximum
relative difference 0.000%.

Short interest from `api.nasdaq.com/api/quote/<TICKER>/short-interest`, 24 fortnightly
settlements per leg, checkpointed because the endpoint's window rolls.
