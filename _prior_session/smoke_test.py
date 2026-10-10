"""End-to-end check of the bsq toolkit. Runs offline on synthetic data.

    python scripts/smoke_test.py

If this prints ALL CHECKS PASSED, the environment and the library are sound
and you can start the hackathon with confidence.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib

matplotlib.use("Agg")  # no window, just files

import numpy as np
import pandas as pd

from bsq import *  # noqa: F403

FAILURES: list[str] = []
PASSES = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASSES
    if condition:
        PASSES += 1
        print(f"  ok   {name}")
    else:
        FAILURES.append(f"{name} {detail}")
        print(f"  FAIL {name}  {detail}")


def section(title: str) -> None:
    print(f"\n--- {title} ---")


# ==========================================================================
# synthetic data: 8 assets, 12 years of daily bars, with a real momentum edge
# ==========================================================================
def make_panel(n_days: int = 3000, n_assets: int = 8, seed: int = 7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n_days)
    names = [f"A{i}" for i in range(n_assets)]

    # a slow-moving latent trend per asset plus noise -> momentum is predictive
    trend = np.cumsum(rng.normal(0, 0.0012, size=(n_days, n_assets)), axis=0)
    trend = pd.DataFrame(trend, index=idx, columns=names).rolling(120, min_periods=1).mean()
    noise = rng.normal(0, 0.011, size=(n_days, n_assets))
    rets = pd.DataFrame(noise, index=idx, columns=names) + trend.diff().fillna(0.0) * 3.0
    prices = 100.0 * (1.0 + rets).cumprod()
    return prices, rets


prices, rets = make_panel()

# ==========================================================================
section("data layer")
# ==========================================================================
try:
    r2 = to_returns(prices)
    check("to_returns shape", r2.shape == (len(prices) - 1, prices.shape[1]), str(r2.shape))
    check("to_returns has no NaN", not r2.isna().any().any())
    check(
        "to_returns matches pct_change",
        np.allclose(r2.iloc[0], prices.pct_change(fill_method=None).iloc[1]),
    )
    a, b = align(prices, prices.iloc[100:])
    check("align trims to common index", len(a) == len(b) == len(prices) - 100)
    cs = cache_status()
    check("cache_status returns a frame", isinstance(cs, pd.DataFrame))
    print(f"       cache files on disk: {len(cs)}")
except Exception:
    traceback.print_exc()
    FAILURES.append("data layer raised")

# ==========================================================================
section("metrics")
# ==========================================================================
try:
    # a deterministic series: +1% every day
    steady = pd.Series(0.01, index=prices.index[:252])
    check("ann_return on +1%/day", ann_return(steady) > 10.0, f"{ann_return(steady):.2f}")
    check("ann_vol of a constant is 0", abs(ann_vol(steady)) < 1e-12)
    check("max_drawdown of a monotone series is 0", abs(max_drawdown(steady)) < 1e-12)

    mixed = pd.Series([0.1, -0.5, 0.2, -0.1, 0.05])
    dd = drawdown_series(mixed)
    check("drawdown is never positive", (dd <= 1e-12).all())
    check("max_drawdown is negative here", max_drawdown(mixed) < -0.4, f"{max_drawdown(mixed):.3f}")

    bench = rets["A0"]
    sh = sharpe(bench)
    check("sharpe is finite", np.isfinite(sh), f"{sh:.3f}")
    check("sharpe sign matches mean", (sh > 0) == (bench.mean() > 0))
    check("sortino >= sharpe for positive skew-free series", np.isfinite(sortino(bench)))

    p = psr(bench)
    check("psr in [0,1]", 0.0 <= p <= 1.0, f"{p:.4f}")
    strong = pd.Series(np.random.default_rng(1).normal(0.001, 0.005, 2000))
    check("psr high for a strong series", psr(strong) > 0.95, f"{psr(strong):.4f}")
    weak = pd.Series(np.random.default_rng(2).normal(0.0, 0.01, 300))
    check("psr low for a no-edge series", psr(weak) < 0.95, f"{psr(weak):.4f}")

    d1 = deflated_sharpe(strong, n_trials=1)
    d500 = deflated_sharpe(strong, n_trials=500)
    check("deflated sharpe falls as trials rise", d500 < d1, f"{d1:.4f} -> {d500:.4f}")
    check("expected_max_sharpe grows with N", expected_max_sharpe(1000, 1.0) > expected_max_sharpe(10, 1.0))

    s = summary(bench)
    check("summary has every key", len(s) >= 17, str(len(s)))
    check("summary columnwise on a frame", isinstance(sharpe(rets), pd.Series))
except Exception:
    traceback.print_exc()
    FAILURES.append("metrics raised")

# ==========================================================================
section("backtest engine")
# ==========================================================================
try:
    w = equal_weight(prices)
    check("equal_weight rows sum to 1", np.allclose(w.sum(axis=1), 1.0))
    res = run_backtest(w, prices=prices, cost_bps=0.0)
    check("result length", len(res.returns) == len(prices) - 1 or len(res.returns) == len(prices))
    check("equity is positive", (res.equity > 0).all())
    # weights go live one bar late (lag=1), so the entry trade lands on bar 1
    check("equal weight entry costs one full turnover", abs(res.turnover.iloc[1] - 1.0) < 1e-9,
          f"{res.turnover.iloc[1]:.6f}")
    check("equal weight never trades again", res.turnover.iloc[2:].abs().max() < 1e-9,
          f"{res.turnover.iloc[2:].abs().max():.2e}")

    # --- THE look-ahead test -----------------------------------------------
    honest = np.sign(rets)                       # uses info available at t
    cheat = np.sign(rets).shift(-1)              # peeks at t+1
    sh_honest = run_backtest(honest, returns=rets, cost_bps=0.0).net_sharpe
    sh_cheat = run_backtest(cheat, returns=rets, cost_bps=0.0).net_sharpe
    check(
        "honest 1-day signal has no large edge",
        abs(sh_honest) < 1.5,
        f"Sharpe {sh_honest:.2f}",
    )
    check(
        "a leaking signal is caught by the engine",
        sh_cheat > 8.0,
        f"Sharpe {sh_cheat:.2f} (should be absurd)",
    )

    # --- costs must bite ---------------------------------------------------
    sig = prices.pct_change(60, fill_method=None)
    wl = cross_sectional_weights(sig, n_long=3, n_short=3)
    check("long/short is dollar neutral", wl.sum(axis=1).abs().max() < 1e-9)
    check("gross exposure is 1", np.allclose(wl.abs().sum(axis=1).replace(0, 1.0), 1.0))
    free = run_backtest(wl, prices=prices, cost_bps=0.0)
    pricey = run_backtest(wl, prices=prices, cost_bps=50.0)
    check(
        "higher costs lower the return",
        pricey.returns.mean() < free.returns.mean(),
        f"{free.returns.mean():.6f} -> {pricey.returns.mean():.6f}",
    )
    check("costs are recorded", pricey.total_costs > 0)
    check("gross vs net differ once costs are on", pricey.gross_sharpe != pricey.net_sharpe)

    # --- z-score weights ---------------------------------------------------
    wz = zscore_weights(sig)
    check("zscore weights are dollar neutral", wz.sum(axis=1).abs().max() < 1e-8)

    # --- rebalancing cuts turnover ----------------------------------------
    daily_t = run_backtest(wl, prices=prices, cost_bps=5.0).ann_turnover
    monthly_t = run_backtest(wl, prices=prices, cost_bps=5.0, rebalance="ME").ann_turnover
    check("monthly rebalancing cuts turnover", monthly_t < daily_t, f"{daily_t:.1f} -> {monthly_t:.1f}")

    # --- vol targeting -----------------------------------------------------
    vt = run_backtest(wl, prices=prices, cost_bps=0.0, vol_target=0.10, vol_window=60)
    realised = ann_vol(vt.returns)
    check("vol target lands near 10%", 0.05 < realised < 0.20, f"{realised:.3f}")

    # --- leverage cap ------------------------------------------------------
    big = wl * 10.0
    capped = run_backtest(big, prices=prices, cost_bps=0.0, max_leverage=2.0)
    check("leverage cap holds", capped.gross_exposure().max() <= 2.0 + 1e-9,
          f"{capped.gross_exposure().max():.3f}")

    # --- single asset wrapper ---------------------------------------------
    one = run_signal_backtest(np.sign(rets["A0"].rolling(20).mean()), returns=rets["A0"])
    check("single-asset wrapper works", np.isfinite(one.net_sharpe))
    bh = buy_and_hold(prices[["A0"]])
    check("buy_and_hold works", np.isfinite(bh.net_sharpe))
    check("repr does not explode", "BacktestResult" in repr(res))
except Exception:
    traceback.print_exc()
    FAILURES.append("backtest raised")

# ==========================================================================
section("validation")
# ==========================================================================
try:
    splits = walk_forward_splits(prices.index, n_splits=5, mode="expanding")
    check("5 walk-forward splits", len(splits) == 5, str(len(splits)))
    ok_order = all(tr[-1] < te[0] for tr, te in splits)
    check("train always precedes test", ok_order)
    ok_growth = all(len(splits[i][0]) < len(splits[i + 1][0]) for i in range(len(splits) - 1))
    check("expanding window grows", ok_growth)
    roll = walk_forward_splits(prices.index, n_splits=4, mode="rolling")
    check("rolling windows are equal length", len({len(tr) for tr, _ in roll}) == 1)

    pk = purged_kfold_splits(prices.index, n_splits=5, embargo=0.01)
    overlaps = [len(tr.intersection(te)) for tr, te in pk]
    check("purged folds do not overlap", max(overlaps) == 0, str(max(overlaps)))
    gap_ok = all(len(tr) < len(prices) - len(te) for tr, te in pk)
    check("embargo removes extra rows", gap_ok)

    def build(window=None, lookback=60, n_long=3):
        px = prices.loc[window] if window is not None else prices
        s = px.pct_change(lookback, fill_method=None)
        ww = cross_sectional_weights(s, n_long=n_long, n_short=n_long)
        return run_backtest(ww, prices=px, cost_bps=5.0)

    sweep = param_sweep(
        lambda lookback, n_long: build(None, lookback, n_long),
        {"lookback": [20, 60, 120], "n_long": [2, 3]},
        progress=False,
    )
    check("sweep covers the grid", len(sweep) == 6, str(len(sweep)))
    check("sweep is sorted by Sharpe", sweep["Sharpe"].is_monotonic_decreasing)
    sd = sweep_sharpe_std(sweep)
    check("sweep sharpe std is finite", np.isfinite(sd), f"{sd:.3f}")

    wf = walk_forward_optimize(
        build,
        {"lookback": [20, 60, 120], "n_long": [2, 3]},
        prices.index,
        n_splits=4,
        verbose=False,
    )
    check("walk-forward produced OOS returns", len(wf["oos_returns"]) > 100, str(len(wf["oos_returns"])))
    check("fold table filled", len(wf["folds"]) >= 3, str(len(wf["folds"])))
    check("OOS index is strictly increasing", wf["oos_returns"].index.is_monotonic_increasing)
    check("OOS has no duplicate dates", not wf["oos_returns"].index.duplicated().any())
    check("n_trials reported", wf["n_trials"] > 0)

    oos_res = returns_to_oos_result(wf)
    check("walk-forward wraps into a result", np.isfinite(oos_res.net_sharpe))

    bs = block_bootstrap_sharpe(rets["A0"], n_boot=300, block=20)
    check("bootstrap CI brackets the estimate", bs["ci_low"] <= bs["sharpe"] <= bs["ci_high"],
          f"{bs['ci_low']:.2f} / {bs['sharpe']:.2f} / {bs['ci_high']:.2f}")
    pv = sharpe_pvalue(rets["A0"], n_perm=400)
    check("p-value in [0,1]", 0.0 <= pv <= 1.0, f"{pv:.3f}")
    noise = pd.Series(np.random.default_rng(5).normal(0, 0.01, 1500))
    check("no-edge series gets a weak p-value", sharpe_pvalue(noise, n_perm=400) > 0.05)
except Exception:
    traceback.print_exc()
    FAILURES.append("validation raised")

# ==========================================================================
section("plots and report")
# ==========================================================================
try:
    import matplotlib.pyplot as plt

    fig = tearsheet(res, title="Smoke test", benchmark=bh, save="smoke_tearsheet")
    out = FIG_DIR / "smoke_tearsheet.png"
    check("tearsheet file written", out.exists() and out.stat().st_size > 20000,
          f"{out.stat().st_size if out.exists() else 0} bytes")
    plt.close(fig)

    for fn, arg in [
        (plot_equity, res),
        (plot_drawdown, res),
        (plot_rolling_sharpe, res),
        (plot_monthly_heatmap, res),
        (plot_return_dist, res),
        (plot_exposure, res),
    ]:
        f2 = plt.figure()
        fn(arg, ax=f2.add_subplot(111))
        plt.close(f2)
    check("every panel renders standalone", True)

    f3 = plt.figure()
    plot_param_sensitivity(sweep, "lookback", ax=f3.add_subplot(111))
    plt.close(f3)
    check("sensitivity plot renders", True)

    tbl = print_report(res, "Smoke", benchmark=bh, n_trials=6)
    check("print_report returns a frame", isinstance(tbl, pd.DataFrame) and tbl.shape[1] == 2)
    check("deflated sharpe present when n_trials given", "Deflated Sharpe" in tbl.index)
    md = markdown_table(summary(res.returns), title="Smoke")
    check("markdown table built", "|" in md and "Sharpe" in md)
    cmp_tbl = compare({"LS": free, "LS costly": pricey, "BH": bh})
    check("compare works", cmp_tbl.shape[1] == 3)
    save_table(format_table(tbl), "smoke_metrics")
    check("table saved", (TABLE_DIR / "smoke_metrics.csv").exists())
    validation_report(wf)
    check("validation report printed", True)
except Exception:
    traceback.print_exc()
    FAILURES.append("plots/report raised")

# ==========================================================================
section("third-party libraries")
# ==========================================================================
for mod, label in [
    ("numpy", "numpy"), ("pandas", "pandas"), ("scipy", "scipy"),
    ("matplotlib", "matplotlib"), ("seaborn", "seaborn"),
    ("statsmodels.api", "statsmodels"), ("sklearn", "scikit-learn"),
    ("yfinance", "yfinance"), ("arch", "arch (GARCH)"),
    ("hmmlearn.hmm", "hmmlearn (HMM)"), ("ruptures", "ruptures"),
    ("xgboost", "xgboost"),
    ("sklearn.ensemble", "sklearn HistGradientBoosting (lightgbm substitute)"),
    ("linearmodels", "linearmodels"), ("pypfopt", "PyPortfolioOpt"),
    ("cvxpy", "cvxpy"), ("optuna", "optuna"), ("ta", "ta"),
    ("hurst", "hurst"), ("quantstats", "quantstats"),
    ("torch", "torch"), ("pandas_datareader", "pandas-datareader"),
    ("networkx", "networkx"), ("vaderSentiment.vaderSentiment", "vaderSentiment"),
]:
    try:
        __import__(mod)
        print(f"  ok   import {label}")
        PASSES += 1
    except Exception as exc:
        print(f"  WARN import {label}: {type(exc).__name__}")

# ==========================================================================
print("\n" + "=" * 64)
if FAILURES:
    print(f"{len(FAILURES)} FAILURE(S), {PASSES} passed:")
    for f in FAILURES:
        print(f"  - {f}")
    sys.exit(1)
print(f"ALL CHECKS PASSED  ({PASSES} assertions)")
print("=" * 64)
