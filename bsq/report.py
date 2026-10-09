"""Turn results into something you can paste into a slide or a README."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import TABLE_DIR, TRADING_DAYS
from .metrics import summary, summary_table

# how each metric should be rendered
_PERCENT = {
    "Total return", "CAGR", "Ann. vol", "Max drawdown", "Hit rate",
    "Expectancy", "VaR 95%", "CVaR 95%",
}
_RATIO = {
    "Sharpe", "Sortino", "Calmar", "Profit factor", "Skew",
    "Excess kurtosis", "Tail ratio", "Ann. turnover",
}
_PROB = {"PSR (vs 0)", "Deflated Sharpe"}
_INT = {"N periods", "Max DD duration", "N trials"}


def _fmt(name: str, value) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "-"
    if name in _PERCENT:
        return f"{value:.2%}"
    if name in _PROB:
        return f"{value:.3f}"
    if name in _INT:
        return f"{int(value):,}"
    if name in _RATIO:
        return f"{value:.2f}"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def format_summary(s: pd.Series) -> pd.Series:
    """Apply the right formatting to each metric in a summary Series."""
    return pd.Series({k: _fmt(k, v) for k, v in s.items()})


def format_table(df: pd.DataFrame) -> pd.DataFrame:
    """Format a metrics DataFrame (metrics as rows, strategies as columns)."""
    return pd.DataFrame(
        {c: [_fmt(idx, df.loc[idx, c]) for idx in df.index] for c in df.columns},
        index=df.index,
    )


def markdown_table(obj, title: str | None = None) -> str:
    """Markdown for a summary Series/DataFrame - paste straight into a report."""
    if isinstance(obj, pd.Series):
        df = format_summary(obj).to_frame("Value")
    else:
        df = format_table(obj) if obj.dtypes.apply(pd.api.types.is_numeric_dtype).any() else obj
    md = df.to_markdown()
    return f"**{title}**\n\n{md}\n" if title else md


def print_report(
    result,
    title: str = "Strategy",
    benchmark=None,
    benchmark_label: str = "Benchmark",
    n_trials: int | None = None,
    rf: float = 0.0,
) -> pd.DataFrame:
    """Print the headline table and return it (unformatted) for further use.

    ``n_trials`` switches on the Deflated Sharpe - pass the real number of
    configurations you evaluated.
    """
    per = getattr(result, "periods", TRADING_DAYS)
    rets = getattr(result, "returns", result)
    turn = None
    t = getattr(result, "turnover", None)
    if t is not None and len(t):
        turn = float(t.mean() * per)

    main = summary(rets, rf=rf, periods=per, n_trials=n_trials, turnover=turn)
    cols = {title: main}
    if benchmark is not None:
        bench_r = getattr(benchmark, "returns", benchmark)
        cols[benchmark_label] = summary(bench_r, rf=rf, periods=per)

    raw = pd.DataFrame(cols)
    shown = format_table(raw)

    width = max(len(str(i)) for i in shown.index) + 2
    header = "".join(f"{c:>18}" for c in shown.columns)
    print(f"\n{'':{width}}{header}")
    print("-" * (width + 18 * len(shown.columns)))
    for idx in shown.index:
        vals = "".join(f"{shown.loc[idx, c]:>18}" for c in shown.columns)
        print(f"{str(idx):{width}}{vals}")
    print()
    return raw


def compare(strategies: dict, rf: float = 0.0, periods: int = TRADING_DAYS) -> pd.DataFrame:
    """Side-by-side formatted comparison of several strategies."""
    raw = summary_table(strategies, rf=rf, periods=periods)
    print(format_table(raw).to_string())
    return raw


def save_table(df: pd.DataFrame, name: str) -> str:
    """Write a table to outputs/tables as both CSV and Markdown."""
    stem = name.rsplit(".", 1)[0]
    csv_path = TABLE_DIR / f"{stem}.csv"
    md_path = TABLE_DIR / f"{stem}.md"
    df.to_csv(csv_path)
    md_path.write_text(df.to_markdown(), encoding="utf-8")
    print(f"saved {csv_path} and {md_path}")
    return str(csv_path)


def validation_report(wf: dict, periods: int = TRADING_DAYS) -> None:
    """Print the walk-forward verdict: IS vs OOS, fold table, stability."""
    from .metrics import sharpe

    folds = wf.get("folds", pd.DataFrame())
    oos = wf.get("oos_returns", pd.Series(dtype=float))
    is_r = wf.get("is_returns", pd.Series(dtype=float))

    print("\n=== WALK-FORWARD VALIDATION ===")
    if len(folds):
        print(folds.to_string(index=False))
    print(f"\nIn-sample Sharpe (selected params) : {sharpe(is_r, periods=periods):.2f}")
    print(f"Out-of-sample Sharpe (stitched)    : {sharpe(oos, periods=periods):.2f}")
    print(f"Configurations evaluated           : {wf.get('n_trials', '?')}")
    if wf.get("param_stability"):
        print("\nParameter stability (how often each value was chosen):")
        for k, counts in wf["param_stability"].items():
            print(f"  {k}: {counts}")
    decay = None
    if len(is_r) and len(oos):
        si, so = sharpe(is_r, periods=periods), sharpe(oos, periods=periods)
        if np.isfinite(si) and si != 0:
            decay = 1.0 - so / si
    if decay is not None:
        print(f"\nSharpe decay IS -> OOS: {decay:.0%}")
        if decay > 0.6:
            print("  WARNING: most of the edge vanishes out of sample. Simplify.")
    print()
