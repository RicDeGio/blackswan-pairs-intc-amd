"""Tests for the time-varying hedge ratio filter.

The two things that could silently ruin this extension are a filter that does
not track a known beta, and a residual that quietly uses the observation it is
supposed to be predicting. Both are tested directly.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bsq import kalman
from bsq.kalman import KalmanError


def _pair(beta_path: np.ndarray, noise: float = 0.01, seed: int = 0) -> pd.DataFrame:
    """Build a pair whose true beta follows a given path."""
    rng = np.random.default_rng(seed)
    n = len(beta_path)
    log_b = np.cumsum(rng.normal(0, 0.02, n)) + 3.0
    log_a = 0.5 + beta_path * log_b + rng.normal(0, noise, n)
    idx = pd.bdate_range("2000-01-03", periods=n)
    return pd.DataFrame({"A": np.exp(log_a), "B": np.exp(log_b)}, index=idx)


def test_filter_converges_to_a_constant_beta() -> None:
    """With a fixed true beta the filter should settle on it."""
    px = _pair(np.full(3000, 1.4))
    res = kalman.filter_hedge_ratio(
        px, delta=1e-4, obs_var=1e-4, init_alpha=0.0, init_beta=1.0
    )
    assert res.beta.iloc[-500:].mean() == pytest.approx(1.4, abs=0.08)


def test_filter_tracks_a_beta_that_moves() -> None:
    """A step change in the true beta must show up in the filtered beta.

    Notes
    -----
    This is the property the whole extension rests on. A filter that cannot
    follow a moving hedge ratio would make the comparison against static OLS
    meaningless, because both would be measuring the same thing.
    """
    n = 6000
    beta_path = np.where(np.arange(n) < n // 2, 0.7, 1.6)
    px = _pair(beta_path)
    res = kalman.filter_hedge_ratio(
        px, delta=1e-3, obs_var=1e-4, init_alpha=0.0, init_beta=0.7
    )
    before = res.beta.iloc[n // 2 - 300 : n // 2].mean()
    after = res.beta.iloc[-300:].mean()
    assert after - before > 0.4, f"filter did not track the step: {before} -> {after}"


def test_residual_does_not_use_the_current_observation() -> None:
    """A spike at t must leave every earlier residual untouched.

    Notes
    -----
    The look-ahead test for this module. The prediction error at t has to be
    formed from the state carried out of t-1; if the update ran first, the
    residual would partly explain away the very observation it is supposed to
    predict, and the series would look tradeable without being so.
    """
    px = _pair(np.full(1500, 1.2))
    spiked = px.copy()
    spiked.iloc[1000, 0] *= 1.5

    base = kalman.filter_hedge_ratio(
        px, delta=1e-4, obs_var=1e-4, init_alpha=0.5, init_beta=1.2
    )
    after = kalman.filter_hedge_ratio(
        spiked, delta=1e-4, obs_var=1e-4, init_alpha=0.5, init_beta=1.2
    )
    pd.testing.assert_series_equal(
        base.residual.iloc[:1000], after.residual.iloc[:1000]
    )
    assert abs(after.residual.iloc[1000]) > 0.3, "the spike should register"


def test_smaller_delta_gives_a_stiffer_beta() -> None:
    """Smaller delta must give a stiffer beta: the knob works."""
    px = _pair(np.linspace(0.6, 1.8, 4000))
    stiff = kalman.filter_hedge_ratio(
        px, delta=1e-7, obs_var=1e-4, init_alpha=0.5, init_beta=0.6
    )
    loose = kalman.filter_hedge_ratio(
        px, delta=1e-2, obs_var=1e-4, init_alpha=0.5, init_beta=0.6
    )
    assert loose.beta.std() > stiff.beta.std()


def test_standardised_residual_is_roughly_unit_scale() -> None:
    """Dividing by the predicted sd should give something near unit variance."""
    px = _pair(np.full(3000, 1.4))
    res = kalman.filter_hedge_ratio(
        px, delta=1e-4, obs_var=1e-4, init_alpha=0.5, init_beta=1.4
    )
    z = res.standardised.iloc[200:]
    assert 0.3 < z.std() < 3.0


@pytest.mark.parametrize("bad_delta", [0.0, 1.0, -0.1, 1.5])
def test_delta_outside_the_unit_interval_raises(bad_delta: float) -> None:
    """An out-of-range delta is an error, not a silent divide-by-zero."""
    px = _pair(np.full(100, 1.0))
    with pytest.raises(KalmanError, match="delta"):
        kalman.filter_hedge_ratio(
            px, delta=bad_delta, obs_var=1e-4, init_alpha=0.0, init_beta=1.0
        )


def test_non_positive_observation_variance_raises() -> None:
    """Zero observation noise would divide by zero on the first update."""
    px = _pair(np.full(100, 1.0))
    with pytest.raises(KalmanError, match="variance"):
        kalman.filter_hedge_ratio(
            px, delta=1e-4, obs_var=0.0, init_alpha=0.0, init_beta=1.0
        )
