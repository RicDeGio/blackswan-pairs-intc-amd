"""Tests for the bootstrap null generator.

The claim this module makes is that resampled paths keep the pair's
correlation and volatility clustering while destroying its long-run level
relationship. Those are testable statements, so they are tested: a bootstrap
that quietly broke the correlation would turn the null distribution into
something easier to beat, and the p-value would flatter the result.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bsq import simulate as sim
from bsq.simulate import SimulationError


@pytest.fixture
def correlated_returns() -> pd.DataFrame:
    """Two return series with a built-in correlation of about 0.6."""
    rng = np.random.default_rng(7)
    n = 4000
    common = rng.normal(0, 0.012, n)
    a = common + rng.normal(0, 0.016, n)
    b = common + rng.normal(0, 0.016, n)
    return pd.DataFrame(
        {"A": a, "B": b}, index=pd.bdate_range("2000-01-03", periods=n)
    )


def test_path_has_the_same_shape_and_index(correlated_returns: pd.DataFrame) -> None:
    """A synthetic path is directly comparable to the original."""
    rng = np.random.default_rng(0)
    path = sim.joint_block_bootstrap(correlated_returns, block=10, rng=rng)
    assert path.shape == correlated_returns.shape
    assert path.index.equals(correlated_returns.index)
    assert list(path.columns) == list(correlated_returns.columns)


def test_cross_correlation_is_preserved(correlated_returns: pd.DataFrame) -> None:
    """Taking the same block from both legs is what keeps them related.

    Notes
    -----
    This is the test that matters for the null distribution to mean anything.
    If the blocks were drawn independently per leg, the synthetic pairs would
    be uncorrelated, the spread would be pure noise, and the strategy would
    look worse on the null than it deserves, inflating its p-value's appeal.
    """
    rng = np.random.default_rng(1)
    original = correlated_returns["A"].corr(correlated_returns["B"])
    got = [
        sim.joint_block_bootstrap(correlated_returns, 10, rng).corr().iloc[0, 1]
        for _ in range(30)
    ]
    assert np.mean(got) == pytest.approx(original, abs=0.05)


def test_independent_resampling_would_destroy_it(
    correlated_returns: pd.DataFrame,
) -> None:
    """Contrast case: resampling each leg separately breaks the correlation.

    Notes
    -----
    Not a test of production code. It pins down what the joint draw is buying,
    so the previous test is not passing for some unrelated reason.
    """
    rng = np.random.default_rng(2)
    a = sim.joint_block_bootstrap(correlated_returns[["A"]], 10, rng)["A"]
    b = sim.joint_block_bootstrap(correlated_returns[["B"]], 10, rng)["B"]
    assert abs(np.corrcoef(a, b)[0, 1]) < 0.15


def test_volatility_clustering_survives(correlated_returns: pd.DataFrame) -> None:
    """Blocks keep short-horizon autocorrelation in absolute returns."""
    rng = np.random.default_rng(3)
    clustered = correlated_returns.copy()
    vol = pd.Series(
        np.where(np.arange(len(clustered)) % 400 < 200, 1.0, 4.0), index=clustered.index
    )
    clustered = clustered.mul(vol, axis=0)

    original = clustered["A"].abs().autocorr(lag=1)
    path = sim.joint_block_bootstrap(clustered, block=20, rng=rng)
    assert path["A"].abs().autocorr(lag=1) > 0.5 * original


def test_marginal_distribution_is_preserved(correlated_returns: pd.DataFrame) -> None:
    """Resampling draws from the observed returns, so the spread of values holds."""
    rng = np.random.default_rng(4)
    path = sim.joint_block_bootstrap(correlated_returns, 10, rng)
    assert path["A"].std() == pytest.approx(correlated_returns["A"].std(), rel=0.15)
    assert set(np.unique(path["A"])).issubset(set(np.unique(correlated_returns["A"])))


def test_block_length_must_fit(correlated_returns: pd.DataFrame) -> None:
    """A block longer than the sample is an error, not a silent truncation."""
    rng = np.random.default_rng(5)
    with pytest.raises(SimulationError, match="at least"):
        sim.joint_block_bootstrap(correlated_returns.iloc[:5], block=10, rng=rng)


def test_prices_round_trip(correlated_returns: pd.DataFrame) -> None:
    """Rebuilding prices from returns reproduces the returns."""
    start = pd.Series({"A": 10.0, "B": 25.0})
    px = sim.prices_from_returns(correlated_returns, start)
    back = px.pct_change()
    back.iloc[0] = px.iloc[0] / start - 1
    pd.testing.assert_frame_equal(back, correlated_returns, atol=1e-12)


def test_pvalue_counts_the_tail() -> None:
    """The p-value is the corrected fraction of the null at or above the value."""
    null = np.arange(100.0)
    assert sim.empirical_pvalue(90.0, null) == pytest.approx(11 / 101)
    assert sim.empirical_pvalue(1000.0, null) == pytest.approx(1 / 101)
    assert sim.empirical_pvalue(-1.0, null) == pytest.approx(101 / 101)


def test_pvalue_is_never_zero() -> None:
    """A finite simulation cannot prove a p-value below 1/(n+1)."""
    assert sim.empirical_pvalue(1e9, np.zeros(1000)) == pytest.approx(1 / 1001)
