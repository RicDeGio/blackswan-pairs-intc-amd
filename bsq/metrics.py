"""Performance and risk metrics.

Everything takes a return Series (or DataFrame, column-wise) of *simple*
per-period returns and an annualisation factor.

Beyond the usual suspects this module has the two metrics that separate a
hackathon toy from a research result:

* ``psr``  - Probabilistic Sharpe Ratio: the probability that the true Sharpe
  exceeds a benchmark, correcting for track-record length, skew and fat tails.
* ``deflated_sharpe`` - the same idea after penalising the number of
  configurations you tried, i.e. how much of your Sharpe is just selection
  bias.

Both come from Bailey & Lopez de Prado. Reporting them tells a reviewer you
know a backtest Sharpe is an estimate, not a fact.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .config import TRADING_DAYS

EULER_GAMMA = 0.5772156649015329


# --------------------------------------------------------------------------
# internals
# --------------------------------------------------------------------------
def _clean(r) -> pd.Series:
    """Coerce to a float Series with no NaN/inf."""
    s = pd.Series(r).astype(float)
    return s.replace([np.inf, -np.inf], np.nan).dropna()


def _colwise(fn, r, **kw):
    """Apply a Series metric across a DataFrame's columns."""
    if isinstance(r, pd.DataFrame):
        return pd.Series({c: fn(r[c], **kw) for c in r.columns})
    return None


# --------------------------------------------------------------------------
# return / risk
# --------------------------------------------------------------------------
def total_return(r, periods: int = TRADING_DAYS) -> float:
    out = _colwise(total_return, r, periods=periods)
    if out is not None:
        return out
    s = _clean(r)
    return float((1.0 + s).prod() - 1.0) if len(s) else np.nan


def ann_return(r, periods: int = TRADING_DAYS) -> float:
    """Geometric (CAGR) annualised return."""
    out = _colwise(ann_return, r, periods=periods)
    if out is not None:
        return out
    s = _clean(r)
    if len(s) == 0:
        return np.nan
    growth = float((1.0 + s).prod())
    years = len(s) / periods
    if years <= 0:
        return np.nan
    if growth <= 0:  # wiped out
        return -1.0
    return growth ** (1.0 / years) - 1.0


def ann_vol(r, periods: int = TRADING_DAYS) -> float:
    out = _colwise(ann_vol, r, periods=periods)
    if out is not None:
        return out
    s = _clean(r)
    return float(s.std(ddof=1) * np.sqrt(periods)) if len(s) > 1 else np.nan


def sharpe(r, rf: float = 0.0, periods: int = TRADING_DAYS) -> float:
    """Annualised Sharpe ratio. ``rf`` is an *annual* risk-free rate."""
    out = _colwise(sharpe, r, rf=rf, periods=periods)
    if out is not None:
        return out
    s = _clean(r) - rf / periods
    sd = s.std(ddof=1)
    if len(s) < 2 or sd == 0 or not np.isfinite(sd):
        return np.nan
    return float(s.mean() / sd * np.sqrt(periods))


def sortino(r, rf: float = 0.0, periods: int = TRADING_DAYS) -> float:
    """Annualised Sortino ratio (target semideviation in the denominator)."""
    out = _colwise(sortino, r, rf=rf, periods=periods)
    if out is not None:
        return out
    s = _clean(r) - rf / periods
    if len(s) < 2:
        return np.nan
    downside = np.sqrt(np.mean(np.minimum(s, 0.0) ** 2))
    if downside == 0:
        return np.nan
    return float(s.mean() / downside * np.sqrt(periods))


def equity_curve(r, start_value: float = 1.0) -> pd.Series:
    s = _clean(r)
    return start_value * (1.0 + s).cumprod()


def drawdown_series(r) -> pd.Series:
    """Underwater curve: equity / running peak - 1 (so <= 0)."""
    eq = equity_curve(r)
    return eq / eq.cummax() - 1.0


def max_drawdown(r) -> float:
    out = _colwise(max_drawdown, r)
    if out is not None:
        return out
    dd = drawdown_series(r)
    return float(dd.min()) if len(dd) else np.nan


def max_drawdown_duration(r) -> int:
    """Longest stretch, in periods, spent below a previous peak."""
    dd = drawdown_series(r)
    if dd.empty:
        return 0
    underwater = dd < 0
    longest = run = 0
    for flag in underwater:
        run = run + 1 if flag else 0
        longest = max(longest, run)
    return int(longest)


def calmar(r, periods: int = TRADING_DAYS) -> float:
    out = _colwise(calmar, r, periods=periods)
    if out is not None:
        return out
    mdd = max_drawdown(r)
    if mdd is None or not np.isfinite(mdd) or mdd == 0:
        return np.nan
    return float(ann_return(r, periods) / abs(mdd))


def hit_rate(r) -> float:
    """Share of periods with a positive return."""
    out = _colwise(hit_rate, r)
    if out is not None:
        return out
    s = _clean(r)
    return float((s > 0).mean()) if len(s) else np.nan


def profit_factor(r) -> float:
    out = _colwise(profit_factor, r)
    if out is not None:
        return out
    s = _clean(r)
    gains = s[s > 0].sum()
    losses = abs(s[s < 0].sum())
    return float(gains / losses) if losses > 0 else np.nan


def expectancy(r) -> float:
    """Mean return per period (the per-trade edge if one period = one trade)."""
    out = _colwise(expectancy, r)
    if out is not None:
        return out
    s = _clean(r)
    return float(s.mean()) if len(s) else np.nan


def var(r, level: float = 0.05) -> float:
    out = _colwise(var, r, level=level)
    if out is not None:
        return out
    s = _clean(r)
    return float(s.quantile(level)) if len(s) else np.nan


def cvar(r, level: float = 0.05) -> float:
    """Expected shortfall: mean of the worst ``level`` tail."""
    out = _colwise(cvar, r, level=level)
    if out is not None:
        return out
    s = _clean(r)
    if len(s) == 0:
        return np.nan
    cut = s.quantile(level)
    tail = s[s <= cut]
    return float(tail.mean()) if len(tail) else np.nan


def skewness(r) -> float:
    s = _clean(r)
    return float(stats.skew(s)) if len(s) > 2 else np.nan


def kurtosis_excess(r) -> float:
    s = _clean(r)
    return float(stats.kurtosis(s, fisher=True)) if len(s) > 3 else np.nan


def tail_ratio(r) -> float:
    """95th percentile gain over 5th percentile loss. >1 is good."""
    s = _clean(r)
    if len(s) < 20:
        return np.nan
    lo = abs(s.quantile(0.05))
    return float(s.quantile(0.95) / lo) if lo > 0 else np.nan


# --------------------------------------------------------------------------
# Bailey / Lopez de Prado: is the Sharpe real?
# --------------------------------------------------------------------------
def psr(r, sr_benchmark: float = 0.0, periods: int = TRADING_DAYS) -> float:
    """Probabilistic Sharpe Ratio.

    P(true Sharpe > ``sr_benchmark``) given the observed track record, its
    length, skew and kurtosis. ``sr_benchmark`` is an *annualised* Sharpe.

    Rule of thumb: below 0.95 you cannot claim the strategy beats the
    benchmark at conventional confidence.
    """
    s = _clean(r)
    n = len(s)
    if n < 10:
        return np.nan
    sd = s.std(ddof=1)
    if sd == 0 or not np.isfinite(sd):
        return np.nan

    sr_hat = s.mean() / sd                      # per period
    sr_star = sr_benchmark / np.sqrt(periods)   # per period
    g3 = stats.skew(s)
    g4 = stats.kurtosis(s, fisher=False)        # non-excess, as the paper wants

    var_term = 1.0 - g3 * sr_hat + (g4 - 1.0) / 4.0 * sr_hat**2
    if var_term <= 0:
        return np.nan
    z = (sr_hat - sr_star) * np.sqrt(n - 1) / np.sqrt(var_term)
    return float(stats.norm.cdf(z))


def expected_max_sharpe(n_trials: int, sr_std: float) -> float:
    """Sharpe you expect from the *best* of ``n_trials`` worthless strategies.

    ``sr_std`` is the cross-sectional std dev of the trial Sharpes, in the
    same units as the Sharpe you pass back in.
    """
    n = max(int(n_trials), 2)
    z1 = stats.norm.ppf(1.0 - 1.0 / n)
    z2 = stats.norm.ppf(1.0 - 1.0 / (n * np.e))
    return float(sr_std * ((1.0 - EULER_GAMMA) * z1 + EULER_GAMMA * z2))


def deflated_sharpe(
    r,
    n_trials: int,
    sr_trials_std: float | None = None,
    periods: int = TRADING_DAYS,
) -> float:
    """Deflated Sharpe Ratio: PSR against the best-of-N selection threshold.

    Parameters
    ----------
    n_trials
        How many configurations you actually evaluated before picking this
        one. Be honest: every parameter you swept counts.
    sr_trials_std
        Annualised std dev of the Sharpes across those trials. If omitted,
        falls back to the iid-normal null value (1 / sqrt(n_obs) per period),
        which is usually optimistic - pass the real dispersion when you have
        it (``param_sweep`` gives it to you).

    Interpretation: a DSR below ~0.95 means the result is indistinguishable
    from the luckiest of your attempts.
    """
    s = _clean(r)
    if len(s) < 10:
        return np.nan
    if sr_trials_std is None:
        sr_std_pp = 1.0 / np.sqrt(len(s))
    else:
        sr_std_pp = sr_trials_std / np.sqrt(periods)
    sr0_pp = expected_max_sharpe(n_trials, sr_std_pp)
    return psr(s, sr_benchmark=sr0_pp * np.sqrt(periods), periods=periods)


# --------------------------------------------------------------------------
# summary
# --------------------------------------------------------------------------
def summary(
    r,
    rf: float = 0.0,
    periods: int = TRADING_DAYS,
    n_trials: int | None = None,
    turnover: float | None = None,
) -> pd.Series:
    """One Series with every headline number. This is what goes in the deck.

    Pass ``n_trials`` to get a Deflated Sharpe alongside the raw one.
    """
    s = _clean(r)
    out = {
        "Total return": total_return(s, periods),
        "CAGR": ann_return(s, periods),
        "Ann. vol": ann_vol(s, periods),
        "Sharpe": sharpe(s, rf, periods),
        "Sortino": sortino(s, rf, periods),
        "Max drawdown": max_drawdown(s),
        "Max DD duration": max_drawdown_duration(s),
        "Calmar": calmar(s, periods),
        "Hit rate": hit_rate(s),
        "Profit factor": profit_factor(s),
        "Expectancy": expectancy(s),
        "Skew": skewness(s),
        "Excess kurtosis": kurtosis_excess(s),
        "VaR 95%": var(s, 0.05),
        "CVaR 95%": cvar(s, 0.05),
        "Tail ratio": tail_ratio(s),
        "PSR (vs 0)": psr(s, 0.0, periods),
        "N periods": len(s),
    }
    if turnover is not None:
        out["Ann. turnover"] = turnover
    if n_trials is not None:
        out["Deflated Sharpe"] = deflated_sharpe(s, n_trials, periods=periods)
        out["N trials"] = n_trials
    return pd.Series(out)


def summary_table(
    strategies: dict,
    rf: float = 0.0,
    periods: int = TRADING_DAYS,
) -> pd.DataFrame:
    """Compare several return series side by side.

    ``strategies`` maps a label to a return Series or a BacktestResult.
    """
    cols = {}
    for name, obj in strategies.items():
        ser = getattr(obj, "returns", obj)
        turn = None
        stats_obj = getattr(obj, "turnover", None)
        if stats_obj is not None and len(stats_obj):
            turn = float(stats_obj.mean() * periods)
        cols[name] = summary(ser, rf=rf, periods=periods, turnover=turn)
    return pd.DataFrame(cols)
