"""Tests for the Phase 2 spread pipeline.

Each test checks a number against a value derived independently of the
implementation: a beta recovered from data built with a known beta, a half-life
recovered from an AR(1) with a known decay rate, a position path worked out by
hand. A test that only asserts the code agrees with itself would not catch the
failures that matter here.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bsq import spread as sp
from bsq.spread import SpreadError


@pytest.fixture
def known_pair() -> pd.DataFrame:
    """Two legs built so that log(A) = 0.5 + 1.4 * log(B) plus small noise."""
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2000-01-03", periods=2000)
    log_b = np.cumsum(rng.normal(0, 0.02, len(idx))) + 3.0
    log_a = 0.5 + 1.4 * log_b + rng.normal(0, 0.01, len(idx))
    return pd.DataFrame({"A": np.exp(log_a), "B": np.exp(log_b)}, index=idx)


# --- hedge ratio ----------------------------------------------------------

def test_fit_recovers_a_known_beta(known_pair: pd.DataFrame) -> None:
    """OLS on log prices must return the beta the data was built with."""
    hr = sp.fit_hedge_ratio(known_pair)
    assert hr.beta == pytest.approx(1.4, abs=0.01)
    assert hr.alpha == pytest.approx(0.5, abs=0.05)
    assert hr.r_squared > 0.99
    assert hr.n_obs == len(known_pair)


def test_fit_records_its_estimation_window(known_pair: pd.DataFrame) -> None:
    """The window is carried on the result so misuse is visible."""
    hr = sp.fit_hedge_ratio(known_pair)
    assert hr.fit_start == known_pair.index[0].date()
    assert hr.fit_end == known_pair.index[-1].date()


def test_build_spread_rejects_a_mismatched_pair(known_pair: pd.DataFrame) -> None:
    """A hedge ratio must not be applied to columns it was not fit on."""
    hr = sp.fit_hedge_ratio(known_pair)
    renamed = known_pair.rename(columns={"A": "X"})
    with pytest.raises(SpreadError, match="do not match"):
        sp.build_spread(renamed, hr)


def test_spread_of_a_known_pair_is_near_constant(known_pair: pd.DataFrame) -> None:
    """With the right beta the spread is the intercept plus noise."""
    hr = sp.fit_hedge_ratio(known_pair)
    s = sp.build_spread(known_pair, hr)
    assert s.mean() == pytest.approx(0.5, abs=0.05)
    assert s.std() < 0.02


# --- half-life ------------------------------------------------------------

def test_half_life_recovers_a_known_ar1_decay() -> None:
    """An AR(1) with phi=0.95 has a half-life of ln(2)/-ln(0.95) ~ 13.5 days."""
    rng = np.random.default_rng(1)
    phi, n = 0.95, 20_000
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + rng.normal(0, 1)
    s = pd.Series(x, index=pd.bdate_range("1990-01-01", periods=n))

    expected = -np.log(2) / np.log(phi)
    assert sp.half_life(s) == pytest.approx(expected, rel=0.1)


def test_half_life_of_a_random_walk_is_infinite() -> None:
    """A series with no pull back to a mean has no finite half-life."""
    rng = np.random.default_rng(2)
    walk = pd.Series(
        np.cumsum(rng.normal(0, 1, 5000)),
        index=pd.bdate_range("1990-01-01", periods=5000),
    )
    hl = sp.half_life(walk)
    assert hl > 500 or hl == float("inf")


def test_mean_crossings_counts_sign_changes() -> None:
    """A square wave around its mean crosses once per half period."""
    s = pd.Series([1.0, 1.0, -1.0, -1.0, 1.0, 1.0, -1.0])
    assert sp.mean_crossings(s) == 3


# --- z-score --------------------------------------------------------------

def test_zscore_statistics_exclude_the_current_observation() -> None:
    """A spike at t must not alter the z-score at any earlier date.

    Notes
    -----
    This is the look-ahead check that matters for this signal. If the rolling
    mean and standard deviation included ``s_t``, a large move would inflate
    the denominator it is divided by and the signal would be damped on exactly
    the days it is supposed to fire.
    """
    rng = np.random.default_rng(3)
    base = pd.Series(
        rng.normal(0, 1, 400), index=pd.bdate_range("2000-01-03", periods=400)
    )
    spiked = base.copy()
    spiked.iloc[300] = 50.0

    z_base = sp.zscore(base, window=60)
    z_spiked = sp.zscore(spiked, window=60)

    pd.testing.assert_series_equal(z_base.iloc[:300], z_spiked.iloc[:300])
    assert z_spiked.iloc[300] > 10, "the spike itself should register as extreme"


def test_zscore_is_computed_from_the_prior_window() -> None:
    """Check one value by hand against a mean and sd taken over t-60..t-1."""
    rng = np.random.default_rng(4)
    s = pd.Series(
        rng.normal(0, 1, 200), index=pd.bdate_range("2000-01-03", periods=200)
    )
    z = sp.zscore(s, window=60)

    i = 150
    prior = s.iloc[i - 60 : i]
    expected = (s.iloc[i] - prior.mean()) / prior.std(ddof=1)
    assert z.iloc[i] == pytest.approx(expected)


def test_zscore_needs_more_rows_than_its_window() -> None:
    """Too short a sample is an error, not a frame of NaNs."""
    s = pd.Series(range(10), index=pd.bdate_range("2000-01-03", periods=10))
    with pytest.raises(SpreadError, match="more than"):
        sp.zscore(s, window=60)


# --- positions ------------------------------------------------------------

def test_position_path_matches_a_hand_worked_example() -> None:
    """Entry at 2.0, exit at 0.5, on a path whose answer is written out."""
    z = pd.Series([0.0, 2.5, 1.8, 0.4, -0.2, -2.1, -1.0, -0.4, 0.0])
    #              flat  short short flat flat  long  long  flat flat
    expected = [0.0, -1.0, -1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0]
    got = sp.positions(z, entry=2.0, exit_=0.5)
    assert list(got) == expected


def test_a_position_is_held_until_it_reverts_not_just_one_day() -> None:
    """Crossing the entry level once keeps the position on while z stays out."""
    z = pd.Series([2.5] + [2.2] * 10 + [0.1])
    got = sp.positions(z, entry=2.0, exit_=0.5)
    assert (got.iloc[:11] == -1.0).all()
    assert got.iloc[11] == 0.0


def test_exit_at_zero_holds_until_the_mean_is_crossed() -> None:
    """With exit=0 a long closes only once z reaches zero."""
    z = pd.Series([-2.5, -2.0, -1.0, -0.1, 0.0, 0.3])
    got = sp.positions(z, entry=2.0, exit_=0.0)
    assert list(got) == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0]


def test_nan_zscore_forces_flat() -> None:
    """Before the rolling window fills there is no signal, so no position."""
    z = pd.Series([np.nan, np.nan, -2.5, -1.0])
    got = sp.positions(z, entry=2.0, exit_=0.5)
    assert list(got) == [0.0, 0.0, 1.0, 1.0]


def test_exit_must_be_below_entry() -> None:
    """A configuration that could never close is refused up front."""
    z = pd.Series([0.0, 1.0])
    with pytest.raises(SpreadError, match="must be below"):
        sp.positions(z, entry=2.0, exit_=2.0)


# --- weights --------------------------------------------------------------

def test_weights_are_dollar_neutral_in_the_hedge_ratio(known_pair: pd.DataFrame) -> None:
    """Long the spread is long 1 of A against beta of B, scaled to gross 1."""
    hr = sp.fit_hedge_ratio(known_pair)
    pos = pd.Series([1.0, 0.0, -1.0], index=known_pair.index[:3])
    w = sp.spread_weights(pos, hr)

    assert w.loc[w.index[0], "A"] == pytest.approx(1 / (1 + hr.beta))
    assert w.loc[w.index[0], "B"] == pytest.approx(-hr.beta / (1 + hr.beta))
    assert w.loc[w.index[0]].abs().sum() == pytest.approx(1.0)
    assert (w.loc[w.index[1]] == 0.0).all()
    assert w.loc[w.index[2], "A"] == pytest.approx(-1 / (1 + hr.beta))


def test_leg_ratio_equals_the_hedge_ratio(known_pair: pd.DataFrame) -> None:
    """The whole point of beta: the B leg is beta times the A leg."""
    hr = sp.fit_hedge_ratio(known_pair)
    w = sp.spread_weights(pd.Series([1.0], index=known_pair.index[:1]), hr)
    assert abs(w.iloc[0]["B"] / w.iloc[0]["A"]) == pytest.approx(hr.beta)


# --- end to end -----------------------------------------------------------

def test_run_config_trades_and_respects_the_execution_lag(
    known_pair: pd.DataFrame,
) -> None:
    """A full run produces trades, and the engine holds weights with a lag."""
    hr = sp.fit_hedge_ratio(known_pair)
    cfg = sp.run_config(known_pair, hr, entry=2.0, exit_=0.5, window=60)

    assert cfg.n_trades > 0
    assert 0.0 < cfg.time_in_market < 1.0
    held = cfg.result.weights
    pd.testing.assert_frame_equal(
        held.loc[cfg.positions.index[1:]],
        sp.spread_weights(cfg.positions, hr).shift(1).loc[cfg.positions.index[1:]],
        check_names=False,
    )


def test_costs_reduce_returns(known_pair: pd.DataFrame) -> None:
    """Net is below gross whenever anything was traded."""
    hr = sp.fit_hedge_ratio(known_pair)
    cfg = sp.run_config(known_pair, hr, entry=2.0, exit_=0.5, window=60, cost_bps=5)
    assert cfg.result.costs.sum() > 0
    assert cfg.result.returns.sum() < cfg.result.gross_returns.sum()


# --- warm-up slicing ------------------------------------------------------

def test_slice_run_uses_prior_history_for_the_zscore(known_pair: pd.DataFrame) -> None:
    """The first day of a slice must have a defined z-score, not a NaN.

    Notes
    -----
    Running the signal on a bare slice would blank the first ``window`` days,
    quietly removing the start of the out-of-sample period from the test.
    """
    hr = sp.fit_hedge_ratio(known_pair)
    start = known_pair.index[1200].date()

    warm = sp.run_config_on_slice(known_pair, hr, 2.0, 0.5, 60, start=start)
    bare = sp.run_config(known_pair.loc[known_pair.index.date >= start], hr, 2.0, 0.5, 60)

    assert warm.result.returns.index[0].date() == start
    assert warm.positions.notna().all()
    # The warmed-up run can hold a position on day one; the bare one cannot.
    assert warm.time_in_market >= bare.time_in_market


def test_slice_run_measures_only_the_slice(known_pair: pd.DataFrame) -> None:
    """Warm-up contributes history, never returns."""
    hr = sp.fit_hedge_ratio(known_pair)
    start = known_pair.index[1200].date()
    res = sp.run_config_on_slice(known_pair, hr, 2.0, 0.5, 60, start=start)
    assert (res.result.returns.index.date >= start).all()
    assert len(res.result.returns) == int((known_pair.index.date >= start).sum())


def test_slice_run_needs_enough_warmup(known_pair: pd.DataFrame) -> None:
    """Too little history before the slice is an error, not a silent blank."""
    hr = sp.fit_hedge_ratio(known_pair)
    with pytest.raises(SpreadError, match="warm-up"):
        sp.run_config_on_slice(
            known_pair, hr, 2.0, 0.5, 60, start=known_pair.index[10].date()
        )
