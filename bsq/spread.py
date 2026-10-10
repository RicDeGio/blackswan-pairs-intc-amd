"""Phase 2: build the spread, test it, turn it into a signal, trade it.

The pipeline is deliberately linear and explicit:

``fit_hedge_ratio`` -> ``build_spread`` -> ``zscore`` -> ``positions``
-> ``spread_weights`` -> ``run_config``

Each step is a plain function over a frame or a series, so any of them can be
inspected on its own in a notebook, and the temporal rules are visible in the
code rather than buried in a class.

Notes
-----
Two temporal rules hold throughout, and both are pre-registered:

1. The hedge ratio is estimated **once, on in-sample data only**, and applied
   unchanged everywhere else. ``fit_hedge_ratio`` records the window it was fit
   on so a later caller cannot forget.
2. The rolling mean and standard deviation behind the z-score are computed on a
   window ending at *t-1*, so the observation being standardised is not part of
   the statistics standardising it. The position implied by ``z_t`` is then
   held from *t+1* by the backtest engine's ``lag=1``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from statsmodels.regression.linear_model import OLS
from statsmodels.tools.tools import add_constant
from statsmodels.tsa.stattools import adfuller

from .backtest import BacktestResult, run_backtest
from .config import DEFAULT_COST_BPS

logger = logging.getLogger(__name__)


class SpreadError(Exception):
    """Raised when the spread pipeline is given something it cannot use."""


@dataclass(frozen=True)
class HedgeRatio:
    """An estimated hedge ratio, with the window it came from.

    Attributes
    ----------
    dependent, independent
        Ticker names, in regression order.
    alpha, beta
        OLS intercept and slope.
    r_squared
        Fit quality on the estimation window.
    n_obs
        Observations used.
    fit_start, fit_end
        The estimation window. Carried so that applying a hedge ratio outside
        the window it was fit on is a visible act rather than an accident.
    on_log_prices
        Whether the regression ran on log prices.
    """

    dependent: str
    independent: str
    alpha: float
    beta: float
    r_squared: float
    n_obs: int
    fit_start: date
    fit_end: date
    on_log_prices: bool = True

    def __str__(self) -> str:
        space = "log prices" if self.on_log_prices else "prices"
        return (
            f"{self.dependent} = {self.alpha:.4f} + {self.beta:.4f} * {self.independent} "
            f"({space}, R2 {self.r_squared:.3f}, n={self.n_obs}, "
            f"{self.fit_start} to {self.fit_end})"
        )


def fit_hedge_ratio(
    prices: pd.DataFrame,
    log_prices: bool = True,
) -> HedgeRatio:
    """Estimate the hedge ratio by OLS of the first column on the second.

    Parameters
    ----------
    prices
        Two-column price frame. The first column is the dependent variable.
    log_prices
        Regress log prices rather than raw prices.

    Returns
    -------
    HedgeRatio
        The fitted relationship, tagged with its estimation window.

    Raises
    ------
    SpreadError
        If the frame does not have exactly two columns, or if the estimated
        beta is not strictly positive.

    Notes
    -----
    Log prices, not raw prices: over this sample both legs move by more than an
    order of magnitude, and a beta fitted on raw levels would be dominated by
    whichever era had the largest absolute prices. On logs, beta is an
    elasticity -- "a 1% move in B goes with a beta% move in A" -- which is
    comparable across decades, and the resulting spread is a log ratio whose
    units do not drift with the price level.

    A non-positive beta would mean the two legs move against each other on
    average, which for two companies in the same industry signals a data
    problem rather than a tradeable relationship, so it is refused rather than
    quietly hedged backwards.
    """
    if prices.shape[1] != 2:
        raise SpreadError(f"need exactly two columns, got {list(prices.columns)}")
    if prices.isna().any().any():
        raise SpreadError("price frame contains NaNs")

    a, b = prices.columns[:2]
    data = np.log(prices) if log_prices else prices
    model = OLS(data[a], add_constant(data[b])).fit()
    alpha, beta = float(model.params.iloc[0]), float(model.params.iloc[1])

    if beta <= 0:
        raise SpreadError(f"estimated beta is {beta:.4f}; a hedge ratio must be positive")

    hr = HedgeRatio(
        dependent=str(a), independent=str(b), alpha=alpha, beta=beta,
        r_squared=float(model.rsquared), n_obs=int(model.nobs),
        fit_start=prices.index[0].date(), fit_end=prices.index[-1].date(),
        on_log_prices=log_prices,
    )
    # Debug, not info: this is called once per path inside the Phase 5
    # bootstrap, where 600+ info lines would bury the result.
    logger.debug("hedge ratio: %s", hr)
    return hr


def build_spread(prices: pd.DataFrame, hr: HedgeRatio) -> pd.Series:
    """Combine the two legs into the spread implied by a hedge ratio.

    Parameters
    ----------
    prices
        Two-column price frame with the same column names the ratio was fit on.
    hr
        A fitted hedge ratio.

    Returns
    -------
    pd.Series
        ``log(A) - beta * log(B)`` (or the raw-price equivalent), named
        ``"spread"``.

    Raises
    ------
    SpreadError
        If the frame's columns do not match the ones the ratio was fit on.

    Notes
    -----
    The intercept is deliberately left out. It only shifts the spread by a
    constant, and the z-score removes any constant level anyway; keeping the
    spread free of it makes the series easier to compare across subperiods.
    """
    expected = (hr.dependent, hr.independent)
    if tuple(prices.columns[:2]) != expected:
        raise SpreadError(
            f"columns {tuple(prices.columns[:2])} do not match the fitted pair {expected}"
        )
    data = np.log(prices) if hr.on_log_prices else prices
    spread = data[hr.dependent] - hr.beta * data[hr.independent]
    spread.name = "spread"
    return spread


def adf_test(spread: pd.Series) -> dict[str, float]:
    """Run an Augmented Dickey-Fuller test on the spread.

    Parameters
    ----------
    spread
        The series to test.

    Returns
    -------
    dict
        ``stat``, ``pvalue``, ``n_obs``, and the 1%, 5% and 10% critical values.

    Notes
    -----
    The null is a unit root, i.e. "this wanders and does not come back". A
    small p-value is evidence *against* the null and therefore *for* mean
    reversion. The test is run on a spread whose beta was estimated from the
    same data, so the conventional critical values are optimistic here: the
    regression has already picked the combination that looks most stationary.
    A proper treatment uses Engle-Granger critical values; this is noted in the
    writeup rather than silently ignored.
    """
    stat, pvalue, _, n_obs, crit, _ = adfuller(
        spread.dropna(), autolag="AIC", result_object=False
    )
    return {
        "stat": float(stat), "pvalue": float(pvalue), "n_obs": int(n_obs),
        "crit_1pct": float(crit["1%"]), "crit_5pct": float(crit["5%"]),
        "crit_10pct": float(crit["10%"]),
    }


def half_life(spread: pd.Series) -> float:
    """Estimate how long the spread takes to close half of a deviation.

    Parameters
    ----------
    spread
        The series to measure.

    Returns
    -------
    float
        Half-life in trading days, or ``inf`` when the fitted process is not
        mean-reverting.

    Notes
    -----
    Fits the discrete Ornstein-Uhlenbeck form
    ``delta_s_t = a + lambda * s_{t-1} + e_t`` and reads the half-life off as
    ``-ln(2) / ln(1 + lambda)``. A non-negative ``lambda`` means deviations
    grow rather than decay, which has no finite half-life; returning ``inf``
    rather than a negative number keeps the failure visible at the call site.

    The half-life is the number that decides whether a signal is tradeable at
    all: a spread that takes four years to revert cannot be traded on a 60-day
    z-score, whatever the backtest says.
    """
    s = spread.dropna()
    lagged = s.shift(1).dropna()
    delta = s.diff().dropna()
    idx = lagged.index.intersection(delta.index)
    model = OLS(delta.loc[idx], add_constant(lagged.loc[idx])).fit()
    lam = float(model.params.iloc[1])
    if lam >= 0:
        return float("inf")
    return float(-np.log(2) / np.log(1 + lam))


def mean_crossings(spread: pd.Series) -> int:
    """Count how many times the spread crosses its own full-sample mean.

    Parameters
    ----------
    spread
        The series to count crossings on.

    Returns
    -------
    int
        Number of sign changes of ``spread - mean(spread)``.

    Notes
    -----
    A blunt but hard-to-fool companion to the ADF test: a genuinely
    mean-reverting series crosses its mean constantly, and no choice of
    estimation window can hide a series that crosses nine times in thirty-five
    years.
    """
    centred = spread.dropna() - spread.dropna().mean()
    return int((np.sign(centred).diff().fillna(0) != 0).sum())


def zscore(spread: pd.Series, window: int) -> pd.Series:
    """Standardise the spread against its own trailing statistics.

    Parameters
    ----------
    spread
        The spread series.
    window
        Lookback in trading days for the mean and standard deviation.

    Returns
    -------
    pd.Series
        ``(s_t - mean) / sd``, where mean and sd are taken over the window
        **ending at t-1**. Leading rows without a full window are NaN.

    Raises
    ------
    SpreadError
        If the series is not longer than the window.

    Notes
    -----
    Shifting before rolling is what keeps ``s_t`` out of the statistics that
    standardise it. Without the shift, a large move inflates the very standard
    deviation it is measured against and the z-score is damped on exactly the
    days the signal is supposed to fire.
    """
    if len(spread) <= window:
        raise SpreadError(f"need more than {window} observations, got {len(spread)}")
    prior = spread.shift(1)
    mu = prior.rolling(window).mean()
    sd = prior.rolling(window).std(ddof=1)
    z = (spread - mu) / sd.replace(0.0, np.nan)
    z.name = "zscore"
    return z


def positions(z: pd.Series, entry: float, exit_: float) -> pd.Series:
    """Turn a z-score into a held position in the spread.

    Parameters
    ----------
    z
        Z-score series.
    entry
        Absolute z-score at which a position is opened.
    exit_
        Absolute z-score at which an open position is closed, on the way back
        toward zero. ``0.0`` means hold until the spread crosses its mean.
    entry, exit_
        ``exit_`` must be below ``entry``.

    Returns
    -------
    pd.Series
        ``+1`` long the spread (long A, short beta of B), ``-1`` short the
        spread, ``0`` flat. Indexed like ``z``.

    Raises
    ------
    SpreadError
        If ``exit_`` is not strictly below ``entry``, or either is negative.

    Notes
    -----
    This is a state machine, not a threshold function: whether the position is
    open at *t* depends on what happened before *t*, which is what makes
    "close when it reverts" meaningful. A long opened at ``z = -2`` closes when
    ``z >= -exit_``; a short opened at ``z = +2`` closes when ``z <= +exit_``.

    The loop reads each value once, in order, and never looks at ``z[i+1:]``.
    """
    if entry <= 0 or exit_ < 0:
        raise SpreadError(f"thresholds must be non-negative (entry={entry}, exit={exit_})")
    if exit_ >= entry:
        raise SpreadError(f"exit ({exit_}) must be below entry ({entry})")

    out = np.zeros(len(z), dtype=float)
    state = 0.0
    values = z.to_numpy()
    for i, zi in enumerate(values):
        if np.isnan(zi):
            state = 0.0
        elif state == 0.0:
            if zi > entry:
                state = -1.0
            elif zi < -entry:
                state = 1.0
        elif state == 1.0 and zi >= -exit_:
            state = 0.0
        elif state == -1.0 and zi <= exit_:
            state = 0.0
        out[i] = state

    pos = pd.Series(out, index=z.index, name="position")
    assert pos.isin([-1.0, 0.0, 1.0]).all(), "position outside {-1, 0, 1}"
    return pos


def spread_weights(pos: pd.Series, hr: HedgeRatio) -> pd.DataFrame:
    """Convert spread positions into per-leg portfolio weights.

    Parameters
    ----------
    pos
        Position in the spread: ``+1``, ``0`` or ``-1``.
    hr
        The hedge ratio defining the leg sizes.

    Returns
    -------
    pd.DataFrame
        Two columns, named for the two legs, with gross exposure of exactly 1
        whenever a position is open and 0 when flat.

    Notes
    -----
    Being long the spread means long one unit of A against ``beta`` units of B.
    Dividing by ``1 + beta`` normalises gross exposure to 1 so that an open
    position always risks the same notional and the Sharpe ratio is not an
    artefact of the hedge ratio's size. The normalisation is a constant, so it
    scales returns without changing their shape.
    """
    scale = 1.0 / (1.0 + hr.beta)
    w = pd.DataFrame(
        {hr.dependent: pos * scale, hr.independent: -pos * hr.beta * scale},
        index=pos.index,
    )
    gross = w.abs().sum(axis=1)
    open_rows = pos != 0
    assert np.allclose(gross[open_rows], 1.0), "gross exposure is not 1 while in a position"
    assert np.allclose(gross[~open_rows], 0.0), "non-zero exposure while flat"
    return w


@dataclass(frozen=True)
class ConfigResult:
    """One evaluated configuration: the parameters, the backtest, the trades.

    Attributes
    ----------
    entry, exit_, window
        The configuration.
    result
        The backtest output.
    positions
        The held position series, before the engine's execution lag.
    n_trades
        Number of times a position was opened.
    time_in_market
        Fraction of days with an open position.
    """

    entry: float
    exit_: float
    window: int
    result: BacktestResult
    positions: pd.Series
    n_trades: int
    time_in_market: float

    @property
    def params(self) -> dict[str, float | int]:
        """Return the configuration as a plain dict, for logging."""
        return {"entry_z": self.entry, "exit_z": self.exit_, "window": self.window}


def run_config(
    prices: pd.DataFrame,
    hr: HedgeRatio,
    entry: float,
    exit_: float,
    window: int,
    cost_bps: float = DEFAULT_COST_BPS,
) -> ConfigResult:
    """Run one full configuration of the Phase 2 signal.

    Parameters
    ----------
    prices
        Two-column price frame for the period being tested.
    hr
        Hedge ratio, estimated elsewhere and on in-sample data only.
    entry, exit_
        Z-score thresholds.
    window
        Lookback for the rolling z-score statistics.
    cost_bps
        One-way transaction cost in basis points of traded notional.

    Returns
    -------
    ConfigResult
        The backtest plus the position series and trade statistics.

    Notes
    -----
    This function does not log to the experiment registry. Logging happens at
    the call site, where the caller knows which sample the run belongs to, so
    that an exploratory re-run cannot be mistaken for a declared trial.
    """
    spread = build_spread(prices, hr)
    z = zscore(spread, window)
    pos = positions(z, entry, exit_)
    weights = spread_weights(pos, hr)
    result = run_backtest(weights, prices=prices, cost_bps=cost_bps, lag=1)

    opened = int(((pos != 0) & (pos.shift(1).fillna(0) == 0)).sum())
    in_market = float((pos != 0).mean())
    return ConfigResult(
        entry=entry, exit_=exit_, window=window, result=result,
        positions=pos, n_trades=opened, time_in_market=in_market,
    )


def rolling_hedge_ratio(
    prices: pd.DataFrame,
    window: int,
    step: int = 1,
    log_prices: bool = True,
) -> pd.DataFrame:
    """Re-estimate the hedge ratio on a moving window.

    Parameters
    ----------
    prices
        Two-column price frame.
    window
        Estimation window in trading days.
    step
        Re-estimate every ``step`` days. ``1`` estimates on every day.
    log_prices
        Regress log prices rather than raw prices.

    Returns
    -------
    pd.DataFrame
        Indexed by the last date of each window, with columns ``beta``,
        ``alpha`` and ``r_squared``.

    Raises
    ------
    SpreadError
        If the sample is shorter than the window.

    Notes
    -----
    Each row uses only data inside its own window, which ends on that row's
    date, so the series is usable as a diagnostic without any look-ahead. It
    is a diagnostic only: Phase 2 trades the single static hedge ratio, and
    swapping in a time-varying one would be a different strategy, not a
    measurement of this one.
    """
    if len(prices) < window:
        raise SpreadError(f"need at least {window} rows, got {len(prices)}")
    a, b = prices.columns[:2]
    data = np.log(prices) if log_prices else prices

    rows, idx = [], []
    for end in range(window, len(data) + 1, step):
        chunk = data.iloc[end - window : end]
        model = OLS(chunk[a], add_constant(chunk[b])).fit()
        rows.append({
            "alpha": float(model.params.iloc[0]),
            "beta": float(model.params.iloc[1]),
            "r_squared": float(model.rsquared),
        })
        idx.append(data.index[end - 1])
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx, name=data.index.name))


def rolling_adf(spread: pd.Series, window: int, step: int = 1) -> pd.DataFrame:
    """Re-run the ADF test on a moving window of the spread.

    Parameters
    ----------
    spread
        The spread series.
    window
        Test window in trading days.
    step
        Re-test every ``step`` days.

    Returns
    -------
    pd.DataFrame
        Indexed by the last date of each window, with columns ``adf_stat``
        and ``adf_p``.

    Raises
    ------
    SpreadError
        If the series is shorter than the window.

    Notes
    -----
    ``maxlag`` is fixed rather than selected by AIC per window. Letting each
    window choose its own lag order makes the p-values incomparable across
    windows, which is the only thing this series is for.
    """
    if len(spread) < window:
        raise SpreadError(f"need at least {window} rows, got {len(spread)}")
    s = spread.dropna()
    maxlag = int(round(12 * (window / 100) ** 0.25))

    rows, idx = [], []
    for end in range(window, len(s) + 1, step):
        chunk = s.iloc[end - window : end]
        stat, pvalue, *_ = adfuller(
            chunk, maxlag=maxlag, autolag=None, result_object=False
        )
        rows.append({"adf_stat": float(stat), "adf_p": float(pvalue)})
        idx.append(s.index[end - 1])
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx, name=s.index.name))


def run_config_on_slice(
    prices: pd.DataFrame,
    hr: HedgeRatio,
    entry: float,
    exit_: float,
    window: int,
    start: date,
    cost_bps: float = DEFAULT_COST_BPS,
) -> ConfigResult:
    """Run a configuration over a slice, warmed up on the history before it.

    Parameters
    ----------
    prices
        Price frame covering both the warm-up history and the slice.
    hr
        Hedge ratio, estimated elsewhere.
    entry, exit_
        Z-score thresholds.
    window
        Lookback for the rolling z-score statistics.
    start
        First date of the slice being measured. Everything before it is
        warm-up and contributes no return.
    cost_bps
        One-way transaction cost in basis points.

    Returns
    -------
    ConfigResult
        Backtest over the slice only, with trade statistics counted over the
        slice only.

    Raises
    ------
    SpreadError
        If the warm-up history is shorter than the z-score window.

    Notes
    -----
    Needed for the out-of-sample run. On the first day of the out-of-sample
    period a 60-day z-score needs the 60 days before it, which lie in the
    in-sample period. Using them is not look-ahead -- they are history as of
    that date, and a trader standing there would have them -- but computing
    the z-score from scratch on the slice would silently blank the first
    ``window`` days instead, which is a different and worse kind of wrong.

    State carries across the boundary too: a position open on the last day of
    the warm-up is still open on the first day of the slice, which is what
    would actually have happened.
    """
    warmup = prices.loc[prices.index.date < start]
    if len(warmup) < window:
        raise SpreadError(
            f"need {window} warm-up rows before {start}, have {len(warmup)}"
        )

    spread_all = build_spread(prices, hr)
    z_all = zscore(spread_all, window)
    pos_all = positions(z_all, entry, exit_)
    weights_all = spread_weights(pos_all, hr)

    mask = prices.index.date >= start
    result = run_backtest(
        weights_all.loc[mask], prices=prices.loc[mask], cost_bps=cost_bps, lag=1
    )

    pos = pos_all.loc[mask]
    prior = pos_all.shift(1).fillna(0.0).loc[mask]
    opened = int(((pos != 0) & (prior == 0)).sum())
    return ConfigResult(
        entry=entry, exit_=exit_, window=window, result=result,
        positions=pos, n_trades=opened, time_in_market=float((pos != 0).mean()),
    )
