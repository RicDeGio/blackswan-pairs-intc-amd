"""A small, honest, vectorised backtester.

Design decisions that matter, because reviewers look for exactly these:

1. **No look-ahead.** Weights you compute from data up to and including bar
   ``t`` are shifted by ``lag`` (default 1) before they earn anything. If a
   signal is available only after the close, lag=1 is the honest choice.
2. **Costs are charged on turnover**, not on a notional guess:
   ``cost = |w_t - w_{t-1}| * cost_bps``.
3. **Vol targeting uses past data only** - the scaling factor at ``t`` is
   built from returns up to ``t-1``.
4. Everything returned is a pandas object you can inspect. There is no hidden
   state and no loop over trades, so a 500-name panel runs in milliseconds.

Minimal use::

    w = equal_weight(prices)
    res = run_backtest(prices=prices, weights=w, cost_bps=5)
    print(res.summary())
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import DEFAULT_COST_BPS, TRADING_DAYS
from .metrics import equity_curve, summary


# --------------------------------------------------------------------------
# result container
# --------------------------------------------------------------------------
@dataclass
class BacktestResult:
    """What a backtest hands back. All fields are indexed by date."""

    returns: pd.Series          # net of costs - this is the one you report
    gross_returns: pd.Series
    equity: pd.Series
    weights: pd.DataFrame       # weights actually in force each period
    turnover: pd.Series         # sum |dw| per period
    costs: pd.Series
    periods: int = TRADING_DAYS
    meta: dict = field(default_factory=dict)

    # -- headline numbers --------------------------------------------------
    def summary(self, rf: float = 0.0, n_trials: int | None = None) -> pd.Series:
        return summary(
            self.returns,
            rf=rf,
            periods=self.periods,
            n_trials=n_trials,
            turnover=self.ann_turnover,
        )

    @property
    def ann_turnover(self) -> float:
        """Annualised two-way turnover (1.0 = portfolio replaced once a year)."""
        if self.turnover is None or not len(self.turnover):
            return float("nan")
        return float(self.turnover.mean() * self.periods)

    @property
    def total_costs(self) -> float:
        """Cumulative drag from costs, in return terms."""
        return float(self.costs.sum())

    @property
    def gross_sharpe(self) -> float:
        from .metrics import sharpe

        return sharpe(self.gross_returns, periods=self.periods)

    @property
    def net_sharpe(self) -> float:
        from .metrics import sharpe

        return sharpe(self.returns, periods=self.periods)

    def exposure(self) -> pd.Series:
        """Net exposure (sum of weights) through time."""
        return self.weights.sum(axis=1)

    def gross_exposure(self) -> pd.Series:
        """Gross exposure (sum of |weights|) - leverage check."""
        return self.weights.abs().sum(axis=1)

    def plot(self, title: str = "Strategy", **kw):
        from .plots import tearsheet

        return tearsheet(self, title=title, **kw)

    def __repr__(self) -> str:
        s = self.summary()
        return (
            f"<BacktestResult {len(self.returns)} periods | "
            f"CAGR {s['CAGR']:.2%} | Sharpe {s['Sharpe']:.2f} | "
            f"MaxDD {s['Max drawdown']:.2%} | turnover {self.ann_turnover:.1f}x>"
        )


# --------------------------------------------------------------------------
# weight builders
# --------------------------------------------------------------------------
def equal_weight(prices: pd.DataFrame) -> pd.DataFrame:
    """1/N on every name that has a price, rebalanced every bar."""
    mask = prices.notna()
    n = mask.sum(axis=1).replace(0, np.nan)
    return mask.div(n, axis=0).fillna(0.0)


def zscore_weights(
    signal: pd.DataFrame,
    gross: float = 1.0,
    demean: bool = True,
    clip: float | None = 3.0,
) -> pd.DataFrame:
    """Cross-sectional z-score of a signal, scaled to a gross exposure.

    Dollar-neutral when ``demean=True``: the longs fund the shorts, so the
    result is a pure bet on the signal's ranking rather than on the market.
    """
    s = signal.astype(float)
    if demean:
        s = s.sub(s.mean(axis=1), axis=0)
    sd = s.std(axis=1).replace(0, np.nan)
    z = s.div(sd, axis=0)
    if clip is not None:
        z = z.clip(-clip, clip)
    denom = z.abs().sum(axis=1).replace(0, np.nan)
    return (z.div(denom, axis=0) * gross).fillna(0.0)


def cross_sectional_weights(
    signal: pd.DataFrame,
    n_long: int = 10,
    n_short: int = 10,
    gross: float = 1.0,
) -> pd.DataFrame:
    """Long the top ``n_long``, short the bottom ``n_short``, equally weighted.

    Dollar-neutral if ``n_long == n_short`` and both sides are filled.
    """
    s = signal.astype(float)
    ranks = s.rank(axis=1, ascending=False, na_option="keep")
    valid = s.notna().sum(axis=1)

    longs = ranks.le(n_long) & s.notna()
    if n_short:
        shorts = ranks.gt(valid - n_short, axis=0) & s.notna()
        shorts = shorts & ~longs  # a thin universe must not go long and short the same name
    else:
        shorts = ranks < 0  # all False

    nl = longs.sum(axis=1).replace(0, np.nan)
    ns = shorts.sum(axis=1).replace(0, np.nan)

    w = longs.div(nl, axis=0).fillna(0.0)
    if n_short:
        w = w - shorts.div(ns, axis=0).fillna(0.0)

    # scale so gross exposure equals `gross`
    g = w.abs().sum(axis=1).replace(0, np.nan)
    return (w.div(g, axis=0) * gross).fillna(0.0)


def rebalance_weights(weights: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Only trade on ``freq`` boundaries; hold in between.

    ``freq`` is a pandas offset alias: "W" weekly, "ME" month-end,
    "QE" quarter-end. Cuts turnover (and cost) hard.
    """
    # Snap each period boundary onto a date that actually exists in the index,
    # so we never invent a trading day that the market did not have.
    grouper = pd.Series(weights.index, index=weights.index).resample(freq).last().dropna()
    marks = pd.DatetimeIndex(grouper.to_numpy())
    keep = pd.Series(weights.index.isin(marks), index=weights.index)
    held = weights.where(keep, axis=0).ffill()
    # hold the first signal from the start rather than sitting in cash
    return held.fillna(weights.iloc[0]).fillna(0.0)


# --------------------------------------------------------------------------
# the engine
# --------------------------------------------------------------------------
def run_backtest(
    weights: pd.DataFrame,
    prices: pd.DataFrame | None = None,
    returns: pd.DataFrame | None = None,
    cost_bps: float = DEFAULT_COST_BPS,
    lag: int = 1,
    rebalance: str | None = None,
    vol_target: float | None = None,
    vol_window: int = 60,
    max_leverage: float = 3.0,
    periods: int = TRADING_DAYS,
    rf: float = 0.0,
) -> BacktestResult:
    """Run a weights-based backtest.

    Parameters
    ----------
    weights
        Target portfolio weights, one column per asset. Decided using data up
        to and including each row's timestamp.
    prices, returns
        Supply one of them. ``returns`` must be simple per-period returns.
    cost_bps
        One-way transaction cost in basis points of traded notional. 5 bps is
        a sane liquid-equity default; use 10-20 for small caps, 1-2 for
        futures/ETFs.
    lag
        Periods between deciding a weight and earning on it. Keep it at 1
        unless you can justify intrabar execution.
    rebalance
        Optional offset alias ("W", "ME") to trade only periodically.
    vol_target
        Annualised vol target, e.g. 0.10 for 10%. Scaling uses past data only.
    max_leverage
        Cap on gross exposure after vol scaling.

    Returns
    -------
    BacktestResult
    """
    if returns is None:
        if prices is None:
            raise ValueError("pass either prices= or returns=")
        returns = prices.pct_change(fill_method=None)
    returns = returns.astype(float)

    w = weights.astype(float).copy()
    if rebalance:
        w = rebalance_weights(w, rebalance)

    # align on the common grid, then put weights into force with a lag
    idx = returns.index.intersection(w.index)
    cols = [c for c in w.columns if c in returns.columns]
    if not len(idx) or not cols:
        raise ValueError("weights and returns do not overlap in index/columns")
    r = returns.loc[idx, cols].fillna(0.0)
    w = w.loc[idx, cols].fillna(0.0)

    held = w.shift(lag).fillna(0.0)

    # --- optional vol targeting, strictly backward looking ---------------
    if vol_target is not None:
        raw = (held * r).sum(axis=1)
        realised = raw.rolling(vol_window, min_periods=max(10, vol_window // 3)).std()
        realised_ann = realised.shift(1) * np.sqrt(periods)
        scale = (vol_target / realised_ann).replace([np.inf, -np.inf], np.nan)
        scale = scale.clip(upper=max_leverage).fillna(0.0)
        held = held.mul(scale, axis=0)

    # --- cap leverage -----------------------------------------------------
    if max_leverage is not None:
        gross = held.abs().sum(axis=1)
        over = gross > max_leverage
        if over.any():
            factor = pd.Series(1.0, index=held.index)
            factor[over] = max_leverage / gross[over]
            held = held.mul(factor, axis=0)

    # --- pnl, turnover, costs --------------------------------------------
    gross_ret = (held * r).sum(axis=1)
    turnover = held.diff().abs().sum(axis=1)
    if len(turnover):
        turnover.iloc[0] = held.iloc[0].abs().sum()  # cost of getting in
    costs = turnover * (cost_bps / 1e4)
    net_ret = gross_ret - costs

    return BacktestResult(
        returns=net_ret,
        gross_returns=gross_ret,
        equity=equity_curve(net_ret),
        weights=held,
        turnover=turnover,
        costs=costs,
        periods=periods,
        meta={
            "cost_bps": cost_bps,
            "lag": lag,
            "rebalance": rebalance,
            "vol_target": vol_target,
            "max_leverage": max_leverage,
            "n_assets": len(cols),
        },
    )


def run_signal_backtest(
    signal: pd.Series,
    price: pd.Series | None = None,
    returns: pd.Series | None = None,
    **kw,
) -> BacktestResult:
    """Single-asset convenience wrapper.

    ``signal`` is a position in units of notional: +1 long, -1 short, 0 flat,
    or anything in between.
    """
    name = signal.name or "asset"
    w = signal.to_frame(name)
    if returns is not None:
        rr = returns.to_frame(name)
        return run_backtest(w, returns=rr, **kw)
    if price is None:
        raise ValueError("pass either price= or returns=")
    return run_backtest(w, prices=price.to_frame(name), **kw)


def buy_and_hold(prices: pd.DataFrame | pd.Series, periods: int = TRADING_DAYS) -> BacktestResult:
    """The benchmark you must beat before claiming anything."""
    px = prices.to_frame() if isinstance(prices, pd.Series) else prices
    w = equal_weight(px)
    return run_backtest(w, prices=px, cost_bps=0.0, lag=1, periods=periods)
