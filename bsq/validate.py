"""Validation: the part that makes a backtest believable.

Anyone can tune a strategy until the equity curve looks good. The questions a
reviewer actually asks are:

* Would it have worked on data you did not tune on?   -> walk_forward_optimize
* How sensitive is it to the parameters?              -> param_sweep
* Could this Sharpe have come from luck?              -> sharpe_pvalue,
                                                         block_bootstrap_sharpe
* Does your ML cross-validation leak the future?      -> purged_kfold_splits

Use ``walk_forward_optimize`` as the headline result and keep the in-sample
curve only as a "this is what overfitting looks like" slide.
"""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from .config import TRADING_DAYS
from .metrics import sharpe as _sharpe


# --------------------------------------------------------------------------
# splits
# --------------------------------------------------------------------------
def walk_forward_splits(
    index: pd.Index,
    n_splits: int = 5,
    train_periods: int | None = None,
    test_periods: int | None = None,
    mode: str = "expanding",
    min_train: int = 250,
) -> list:
    """Chronological train/test splits - never shuffled.

    Parameters
    ----------
    mode
        ``"expanding"``: training window grows, always starting at the first
        observation (anchored walk-forward).
        ``"rolling"``: fixed-length training window that slides forward.

    Returns
    -------
    list of (train_index, test_index) pairs, in time order.
    """
    n = len(index)
    if test_periods is None:
        test_periods = max((n - min_train) // n_splits, 1)
    if train_periods is None:
        train_periods = max(min_train, n - n_splits * test_periods)

    splits = []
    for k in range(n_splits):
        test_start = train_periods + k * test_periods
        test_end = min(test_start + test_periods, n)
        if test_start >= n or test_end <= test_start:
            break
        train_start = 0 if mode == "expanding" else max(0, test_start - train_periods)
        splits.append((index[train_start:test_start], index[test_start:test_end]))
    return splits


def purged_kfold_splits(
    index: pd.Index,
    n_splits: int = 5,
    embargo: float = 0.01,
    label_horizon: int = 1,
) -> list:
    """K-fold for time series, with purging and an embargo.

    Plain ``KFold`` on financial data leaks: a label at time t uses returns up
    to t+horizon, which may sit in the training set. This removes (purges)
    training observations overlapping the test window and drops an additional
    ``embargo`` fraction right after it.

    Reference: Lopez de Prado, *Advances in Financial Machine Learning*, ch.7.
    """
    n = len(index)
    fold_edges = np.linspace(0, n, n_splits + 1).astype(int)
    emb = int(n * embargo)
    splits = []
    for k in range(n_splits):
        lo, hi = fold_edges[k], fold_edges[k + 1]
        test_idx = index[lo:hi]
        drop_lo = max(0, lo - label_horizon)
        drop_hi = min(n, hi + emb + label_horizon)
        train_mask = np.ones(n, dtype=bool)
        train_mask[drop_lo:drop_hi] = False
        splits.append((index[train_mask], test_idx))
    return splits


# --------------------------------------------------------------------------
# parameter sweeps
# --------------------------------------------------------------------------
def param_sweep(
    build_fn,
    param_grid: dict,
    metric: str = "Sharpe",
    progress: bool = True,
) -> pd.DataFrame:
    """Evaluate every combination in ``param_grid``.

    Parameters
    ----------
    build_fn
        ``f(**params) -> BacktestResult`` (or a return Series).
    param_grid
        e.g. ``{"lookback": [20, 60, 120], "n_long": [5, 10]}``

    Returns
    -------
    DataFrame with one row per combination: the parameters plus the full
    metric summary, sorted by ``metric`` descending.

    Why you want this: the spread of Sharpes across the grid is the input to
    ``deflated_sharpe``. A strategy that only works at one parameter value is
    a curve fit, and the table shows it at a glance.
    """
    from .metrics import summary as _summary

    keys = list(param_grid)
    combos = list(product(*(param_grid[k] for k in keys)))
    rows = []
    for i, combo in enumerate(combos, 1):
        params = dict(zip(keys, combo, strict=True))
        if progress:
            print(f"  [{i}/{len(combos)}] {params}", flush=True)
        try:
            res = build_fn(**params)
        except Exception as exc:
            print(f"    failed: {exc}")
            continue
        rets = getattr(res, "returns", res)
        per = getattr(res, "periods", TRADING_DAYS)
        turn = None
        t = getattr(res, "turnover", None)
        if t is not None and len(t):
            turn = float(t.mean() * per)
        row = dict(params)
        row.update(_summary(rets, periods=per, turnover=turn).to_dict())
        rows.append(row)

    out = pd.DataFrame(rows)
    if len(out) and metric in out.columns:
        out = out.sort_values(metric, ascending=False).reset_index(drop=True)
    return out


def sweep_sharpe_std(sweep: pd.DataFrame, metric: str = "Sharpe") -> float:
    """Std dev of the Sharpes in a sweep - feed this to ``deflated_sharpe``."""
    if metric not in sweep.columns:
        return float("nan")
    return float(sweep[metric].astype(float).std(ddof=1))


# --------------------------------------------------------------------------
# walk-forward optimisation
# --------------------------------------------------------------------------
def walk_forward_optimize(
    build_fn,
    param_grid: dict,
    index: pd.Index,
    n_splits: int = 5,
    metric: str = "Sharpe",
    mode: str = "expanding",
    min_train: int = 250,
    verbose: bool = True,
) -> dict:
    """Pick parameters in-sample, measure out-of-sample, repeat, stitch.

    ``build_fn(window, **params) -> BacktestResult`` must accept a DatetimeIndex
    (or slice) as its first argument and only use data inside it.

    Returns a dict with:
      ``oos_returns``   stitched out-of-sample return series (the honest curve)
      ``folds``         DataFrame: chosen params and IS/OOS metric per fold
      ``is_returns``    stitched in-sample returns of the chosen params
      ``param_stability`` how often each parameter value was selected

    This is the result to lead with. A strategy whose OOS Sharpe collapses to
    zero here was never a strategy.
    """
    splits = walk_forward_splits(
        index, n_splits=n_splits, mode=mode, min_train=min_train
    )
    if not splits:
        raise ValueError("not enough observations for the requested splits")

    keys = list(param_grid)
    combos = list(product(*(param_grid[k] for k in keys)))

    oos_parts, is_parts, fold_rows = [], [], []

    for fold, (train_idx, test_idx) in enumerate(splits, 1):
        best, best_score, best_is = None, -np.inf, None
        for combo in combos:
            params = dict(zip(keys, combo, strict=True))
            try:
                res = build_fn(train_idx, **params)
            except Exception:
                continue
            rets = getattr(res, "returns", res)
            per = getattr(res, "periods", TRADING_DAYS)
            score = _sharpe(rets, periods=per) if metric == "Sharpe" else np.nan
            if np.isfinite(score) and score > best_score:
                best, best_score, best_is = params, score, rets

        if best is None:
            continue

        full_idx = train_idx.union(test_idx)
        res_oos = build_fn(full_idx, **best)
        oos = getattr(res_oos, "returns", res_oos).reindex(test_idx).dropna()
        per = getattr(res_oos, "periods", TRADING_DAYS)

        oos_parts.append(oos)
        if best_is is not None:
            is_parts.append(best_is)

        row = dict(best)
        row.update(
            {
                "fold": fold,
                "train_start": str(train_idx[0])[:10],
                "train_end": str(train_idx[-1])[:10],
                "test_start": str(test_idx[0])[:10],
                "test_end": str(test_idx[-1])[:10],
                "n_test": len(oos),
                "IS_Sharpe": best_score,
                "OOS_Sharpe": _sharpe(oos, periods=per),
            }
        )
        fold_rows.append(row)
        if verbose:
            print(
                f"  fold {fold}: {best} | IS {best_score:.2f} -> "
                f"OOS {row['OOS_Sharpe']:.2f}",
                flush=True,
            )

    oos_returns = (
        pd.concat(oos_parts).sort_index() if oos_parts else pd.Series(dtype=float)
    )
    oos_returns = oos_returns[~oos_returns.index.duplicated()]
    folds = pd.DataFrame(fold_rows)

    stability = {}
    for k in keys:
        if len(folds) and k in folds.columns:
            stability[k] = folds[k].value_counts().to_dict()

    return {
        "oos_returns": oos_returns,
        "is_returns": pd.concat(is_parts).sort_index() if is_parts else pd.Series(dtype=float),
        "folds": folds,
        "param_stability": stability,
        "n_trials": len(combos) * max(len(folds), 1),
    }


# --------------------------------------------------------------------------
# is the Sharpe luck?
# --------------------------------------------------------------------------
def block_bootstrap_sharpe(
    returns: pd.Series,
    n_boot: int = 2000,
    block: int = 20,
    periods: int = TRADING_DAYS,
    seed: int = 0,
) -> dict:
    """Confidence interval for the Sharpe via a moving-block bootstrap.

    Blocks preserve short-run autocorrelation and volatility clustering, which
    an iid bootstrap would destroy.

    Returns the point estimate plus the 5th/50th/95th percentiles.
    """
    r = pd.Series(returns).dropna().to_numpy(dtype=float)
    n = len(r)
    if n < block * 3:
        return {"sharpe": _sharpe(returns, periods=periods), "ci_low": np.nan, "ci_high": np.nan}

    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, n_blocks))

    out = np.empty(n_boot)
    offsets = np.arange(block)
    for b in range(n_boot):
        idx = (starts[b][:, None] + offsets).ravel()[:n]
        sample = r[idx]
        sd = sample.std(ddof=1)
        out[b] = sample.mean() / sd * np.sqrt(periods) if sd > 0 else 0.0

    return {
        "sharpe": float(_sharpe(returns, periods=periods)),
        "ci_low": float(np.percentile(out, 5)),
        "median": float(np.percentile(out, 50)),
        "ci_high": float(np.percentile(out, 95)),
        "p_negative": float((out <= 0).mean()),
    }


def sharpe_pvalue(
    returns: pd.Series,
    n_perm: int = 2000,
    periods: int = TRADING_DAYS,
    seed: int = 0,
) -> float:
    """One-sided p-value for Sharpe > 0 by sign randomisation.

    Flipping the sign of each return at random destroys any edge while keeping
    the return distribution. The p-value is the share of shuffles that beat
    the observed Sharpe.
    """
    r = pd.Series(returns).dropna().to_numpy(dtype=float)
    if len(r) < 20:
        return float("nan")
    obs = r.mean() / r.std(ddof=1) * np.sqrt(periods)
    rng = np.random.default_rng(seed)
    signs = rng.choice([-1.0, 1.0], size=(n_perm, len(r)))
    shuffled = signs * r
    mu = shuffled.mean(axis=1)
    sd = shuffled.std(axis=1, ddof=1)
    sims = np.where(sd > 0, mu / sd * np.sqrt(periods), 0.0)
    return float((sims >= obs).mean())


def returns_to_oos_result(wf: dict, periods: int = TRADING_DAYS):
    """Wrap ``walk_forward_optimize`` output so plots/tearsheets accept it."""
    from .backtest import BacktestResult
    from .metrics import equity_curve

    r = wf["oos_returns"]
    empty = pd.DataFrame(index=r.index)
    return BacktestResult(
        returns=r,
        gross_returns=r,
        equity=equity_curve(r),
        weights=empty,
        turnover=pd.Series(0.0, index=r.index),
        costs=pd.Series(0.0, index=r.index),
        periods=periods,
        meta={"source": "walk_forward_optimize", "n_trials": wf.get("n_trials")},
    )
