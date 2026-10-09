# bsq-hackathon

A small quantitative research toolkit built for a 7-hour hackathon: load data,
build weights, backtest honestly, validate out-of-sample, and produce the
figures and tables that go into the report.

The design goal is that **the rigorous thing is the easy thing** - no look-ahead
by default, costs charged on turnover, walk-forward validation one call away,
and selection bias quantified rather than ignored.

---

## Quick start

```bash
.\.venv\Scripts\Activate.ps1
python scripts/smoke_test.py          # 90 assertions, should print ALL CHECKS PASSED
jupyter lab
```

```python
from bsq import *

prices = load_prices(["SPY", "QQQ", "TLT", "GLD"], start="2010-01-01")
signal = prices.pct_change(120)
weights = cross_sectional_weights(signal, n_long=2, n_short=2)

res = run_backtest(weights, prices=prices, cost_bps=5, rebalance="ME")
print_report(res, "Cross-sectional momentum",
             benchmark=buy_and_hold(prices[["SPY"]]))
tearsheet(res, title="Cross-sectional momentum", save="momentum")
```

---

## Layout

```
bsq/
  config.py     paths, annualisation factors, defaults
  data.py       parquet/pickle cache, loaders, FRED macro, index membership
  metrics.py    Sharpe, Sortino, drawdown, PSR, Deflated Sharpe, full summary
  backtest.py   vectorised engine: lag, costs, turnover, vol targeting, caps
  validate.py   walk-forward, purged k-fold, parameter sweeps, bootstrap
  plots.py      tearsheet and individual panels, house style
  report.py     formatted tables, markdown export, validation report
scripts/
  download_data.py   fill the offline cache
  smoke_test.py      end-to-end verification
data/raw/       cached price and macro data
outputs/        figures and tables
```

---

## What the engine guarantees

| Concern | How it is handled |
|---|---|
| Look-ahead bias | `weights.shift(lag)`, `lag=1` by default: a weight decided at *t* earns the return of *t+1*. The smoke test asserts that a deliberately leaking signal produces an absurd Sharpe, so the detector itself is tested. |
| Transaction costs | `cost = turnover * cost_bps / 10000`, charged every period. Gross and net are both reported. |
| Volatility targeting | Scaling factor built from returns up to *t-1* only. |
| Leverage | Hard cap on gross exposure after scaling. |
| Annualisation | `periods_per_year("1h")` and an explicit `periods=` argument everywhere. |
| Overfitting | `param_sweep` exposes the whole grid; `deflated_sharpe(r, n_trials)` discounts the Sharpe by how many configurations were tried. |
| Validation | `walk_forward_optimize` selects parameters in-sample and measures out-of-sample, then stitches an honest OOS curve. |
| Label leakage in ML | `purged_kfold_splits` with purging and embargo. |
| Statistical significance | `block_bootstrap_sharpe` for a confidence interval, `sharpe_pvalue` for a sign-randomisation test. |

---

## Metrics reported

Total return, CAGR, annualised volatility, Sharpe, Sortino, max drawdown and its
duration, Calmar, hit rate, profit factor, expectancy, skew, excess kurtosis,
VaR and CVaR at 95%, tail ratio, annualised turnover, **Probabilistic Sharpe
Ratio** and **Deflated Sharpe Ratio**.

The last two answer the question a backtest Sharpe cannot: given the length of
the track record, its skew and fat tails, and the number of configurations
tried, how likely is it that the true Sharpe is above zero?

---

## Data cache

`python scripts/download_data.py` fills `data/raw/` with daily OHLCV from 2005
for roughly 90 ETFs, indices, sector and factor funds, FX, crypto and futures,
plus S&P 500 and Nasdaq-100 members, two years of hourly bars, recent 5-minute
bars, and about 29 FRED macro series. Re-running is incremental.

```python
print(cache_status())        # what is on disk
available_tickers()          # which symbols
```

Loading never needs the network once the cache is warm.

---

## Environment notes

Python 3.12.10 in `.venv`, managed with `uv`. Two constraints on this machine:

- **pandas is pinned below 3.0** for library compatibility.
- Windows **Smart App Control** blocks unsigned native extensions, so `pyarrow`
  and `lightgbm` cannot load. The cache therefore uses pickle (pure Python, and
  ~150x faster than the fastparquet fallback), and gradient boosting uses
  `xgboost` or `sklearn.ensemble.HistGradientBoosting*`.

Install anything else into the existing environment with:

```bash
uv pip install --python .venv\Scripts\python.exe PACKAGE
```
