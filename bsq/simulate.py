"""Joint block bootstrap of a pair, used as a null-hypothesis generator.

The question this module exists to answer is not "how variable is my result".
It is "what would this exact research procedure have produced if there were no
long-run relationship to find at all".

Notes
-----
Resampling blocks of consecutive days, **the same block from both legs at
once**, keeps three things that matter and destroys one that matters more:

kept
    the contemporaneous correlation between the two legs, each leg's
    volatility clustering, and each leg's fat-tailed marginal distribution.
destroyed
    any long-run relationship between the two price *levels*. Stitching
    independently drawn blocks together makes the level path a random walk by
    construction, whatever the original series did.

That asymmetry is what makes the resampled paths a null distribution: they are
as similar to the real pair as resampling can make them, except in precisely
the property the strategy is supposed to be exploiting.

The alternative on the Phase 5 menu, an Ornstein-Uhlenbeck process calibrated
on the historical spread, answers a weaker question. Calibrating OU on the
spread assumes the mean reversion being tested, so it can report how variable
performance is *given* that reversion is real, but it cannot say whether it is.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class SimulationError(Exception):
    """Raised when a simulation is asked for something it cannot produce."""


def joint_block_bootstrap(
    returns: pd.DataFrame,
    block: int,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Draw one synthetic joint return path by resampling blocks of days.

    Parameters
    ----------
    returns
        Two-column frame of daily simple returns for both legs.
    block
        Block length in trading days.
    rng
        Random generator, passed in so a run is reproducible from its seed.

    Returns
    -------
    pd.DataFrame
        Same shape, columns and index as ``returns``, built from resampled
        blocks.

    Raises
    ------
    SimulationError
        If the sample is shorter than one block.

    Notes
    -----
    Block start points are drawn uniformly with replacement from every
    position that admits a full block, and the concatenation is truncated to
    the original length. The index of the original frame is reused so the
    synthetic path is directly comparable, but the dates carry no meaning
    beyond ordering.
    """
    n = len(returns)
    if n < block:
        raise SimulationError(f"need at least {block} rows, got {n}")

    values = returns.to_numpy()
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=n_blocks)
    path = np.concatenate([values[s : s + block] for s in starts])[:n]

    assert path.shape == values.shape, "bootstrap path has the wrong shape"
    return pd.DataFrame(path, index=returns.index, columns=returns.columns)


def prices_from_returns(
    returns: pd.DataFrame,
    start_prices: pd.Series,
) -> pd.DataFrame:
    """Rebuild a price path from simple returns.

    Parameters
    ----------
    returns
        Daily simple returns.
    start_prices
        Price of each leg on the day before the first return.

    Returns
    -------
    pd.DataFrame
        Positive price levels, same index and columns as ``returns``.

    Raises
    ------
    SimulationError
        If the reconstruction produces a non-positive price, which would break
        the log regression downstream.
    """
    px = start_prices.to_numpy() * (1.0 + returns).cumprod()
    if not (px > 0).all().all():
        raise SimulationError("reconstructed path contains a non-positive price")
    return px


def empirical_pvalue(observed: float, null: np.ndarray) -> float:
    """One-sided p-value of an observed statistic against a null sample.

    Parameters
    ----------
    observed
        The realised statistic.
    null
        Statistics from the null distribution.

    Returns
    -------
    float
        ``(1 + #{null >= observed}) / (1 + len(null))``.

    Notes
    -----
    The plus-one in numerator and denominator is the standard finite-sample
    correction. It keeps the p-value strictly positive: with 1000 paths the
    smallest reportable value is 1/1001, which is honest about the fact that
    a finite simulation cannot establish a smaller one.
    """
    null = np.asarray(null)
    null = null[np.isfinite(null)]
    if null.size == 0:
        raise SimulationError("null distribution is empty")
    return float((1 + int((null >= observed).sum())) / (1 + null.size))
