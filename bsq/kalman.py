"""Kalman filter for a time-varying hedge ratio.

Replaces the single static OLS beta with one that updates on every
observation. The state is ``[alpha, beta]`` following a random walk, and the
observation is ``log(A)_t = alpha_t + beta_t * log(B)_t + noise``.

Notes
-----
The quantity the strategy trades is the **one-step-ahead prediction error**,
``e_t = y_t - H_t @ theta_{t|t-1}``, where ``theta_{t|t-1}`` is the state
carried forward from *t-1* and never updated with ``y_t`` before the error is
formed. That ordering is the whole reason a Kalman filter is usable here: the
residual at *t* is computed from a hedge ratio that only knows about *t-1*, so
it can be traded on the next bar without look-ahead. Reversing the two steps —
updating first, then taking the residual — produces a beautiful, untradeable
series, and is the standard way this gets done wrong.

``delta`` controls how fast beta is allowed to move. It is the one genuinely
free parameter and is passed in rather than defaulted, so a caller has to
state it.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class KalmanError(Exception):
    """Raised when the filter is given inputs it cannot run on."""


@dataclass(frozen=True)
class KalmanResult:
    """Output of a hedge-ratio filter run.

    Attributes
    ----------
    alpha, beta
        The filtered state at each date, after the update step.
    residual
        One-step-ahead prediction error. This is the spread the signal trades.
    residual_sd
        Square root of the predicted innovation variance at each date.
    """

    alpha: pd.Series
    beta: pd.Series
    residual: pd.Series
    residual_sd: pd.Series

    @property
    def standardised(self) -> pd.Series:
        """Return the residual divided by its own predicted standard deviation.

        Notes
        -----
        The canonical pairs-trading formulation: the filter already supplies a
        forecast variance for each observation, so dividing by it gives a
        z-score with no rolling window and no lookback to choose. Reported
        alongside the rolling-window version rather than instead of it, since
        the rolling version is what keeps this comparable to the rest of the
        study.
        """
        z = self.residual / self.residual_sd.replace(0.0, np.nan)
        z.name = "zscore"
        return z


def filter_hedge_ratio(
    prices: pd.DataFrame,
    delta: float,
    obs_var: float,
    init_alpha: float,
    init_beta: float,
    init_cov: float = 1.0,
    log_prices: bool = True,
) -> KalmanResult:
    """Run a Kalman filter for a time-varying hedge ratio.

    Parameters
    ----------
    prices
        Two-column price frame; the first column is the dependent leg.
    delta
        Controls how fast the state may move: process noise is
        ``delta / (1 - delta)`` on the diagonal. Smaller means a stiffer beta.
    obs_var
        Observation noise variance, in squared log-price units.
    init_alpha, init_beta
        Starting state, normally the in-sample OLS fit.
    init_cov
        Diagonal of the initial state covariance. A large value makes the
        first observations dominate; 1.0 is diffuse for log prices.
    log_prices
        Filter log prices rather than raw prices.

    Returns
    -------
    KalmanResult
        Filtered state, prediction errors and their predicted scale.

    Raises
    ------
    KalmanError
        If the frame is not two columns, contains NaNs, or if ``delta`` is
        outside ``(0, 1)``.

    Notes
    -----
    Standard linear-Gaussian recursion. For each *t*:

    predict
        ``P_pred = P + Q`` (state itself is unchanged, the transition is the
        identity)
    innovation
        ``e = y - H @ theta``, ``S = H @ P_pred @ H.T + R``
    update
        ``K = P_pred @ H.T / S``, ``theta += K * e``,
        ``P = P_pred - K @ H @ P_pred``

    ``e`` and ``S`` are recorded **before** the update, which is what makes
    the residual series tradeable.
    """
    if prices.shape[1] != 2:
        raise KalmanError(f"need exactly two columns, got {list(prices.columns)}")
    if prices.isna().any().any():
        raise KalmanError("price frame contains NaNs")
    if not 0.0 < delta < 1.0:
        raise KalmanError(f"delta must be in (0, 1), got {delta}")
    if obs_var <= 0:
        raise KalmanError(f"observation variance must be positive, got {obs_var}")

    data = np.log(prices) if log_prices else prices
    y = data.iloc[:, 0].to_numpy()
    x = data.iloc[:, 1].to_numpy()
    n = len(y)

    q = delta / (1.0 - delta)
    proc_noise = q * np.eye(2)
    theta = np.array([init_alpha, init_beta], dtype=float)
    cov = init_cov * np.eye(2)

    alphas = np.empty(n)
    betas = np.empty(n)
    resid = np.empty(n)
    resid_sd = np.empty(n)

    for t in range(n):
        obs = np.array([1.0, x[t]])

        cov_pred = cov + proc_noise
        err = y[t] - obs @ theta                      # uses theta from t-1 only
        var = float(obs @ cov_pred @ obs + obs_var)
        resid[t] = err
        resid_sd[t] = np.sqrt(var)

        gain = (cov_pred @ obs) / var
        theta = theta + gain * err
        cov = cov_pred - np.outer(gain, obs @ cov_pred)

        alphas[t] = theta[0]
        betas[t] = theta[1]

    idx = prices.index
    logger.info(
        "Kalman filter: delta=%.1e, beta from %.4f to %.4f (min %.4f, max %.4f)",
        delta, betas[0], betas[-1], betas.min(), betas.max(),
    )
    return KalmanResult(
        alpha=pd.Series(alphas, index=idx, name="alpha"),
        beta=pd.Series(betas, index=idx, name="beta"),
        residual=pd.Series(resid, index=idx, name="spread"),
        residual_sd=pd.Series(resid_sd, index=idx, name="residual_sd"),
    )
