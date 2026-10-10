"""Tests for the out-of-sample lock and the pair loader's temporal discipline.

The lock is the one piece of this project that is a claim about *process* rather
than about data, so it is the piece that most needs a test: an unlock mechanism
nobody verified is not evidence of anything.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from bsq import pairs, registry
from bsq.pairs import OutOfSampleLockedError, PairsError


@pytest.fixture(autouse=True)
def isolated_registry(tmp_path, monkeypatch) -> None:
    """Point the registry at a throwaway database for the duration of a test.

    Notes
    -----
    Without this, every test that exercises a legitimate unlock would append a
    real ``oos_unlock`` row to ``outputs/experiments.sqlite``. That file is
    evidence of when the out-of-sample period was first touched, so test runs
    must not be able to write to it.
    """
    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "test_experiments.sqlite")


@pytest.fixture
def prices() -> pd.DataFrame:
    """Synthetic two-leg price frame spanning the pre-registered split date."""
    idx = pd.bdate_range("2013-01-01", "2017-12-31")
    return pd.DataFrame(
        {"INTC": range(100, 100 + len(idx)), "AMD": range(10, 10 + len(idx))},
        index=idx,
        dtype=float,
    )


def test_in_sample_stops_strictly_before_split(prices: pd.DataFrame) -> None:
    """The in-sample slice must not contain the split date itself."""
    is_df = pairs.in_sample(prices)
    assert is_df.index.max().date() < pairs.SPLIT_DATE
    assert is_df.index.max().year == 2014


def test_out_of_sample_is_locked_by_default(prices: pd.DataFrame) -> None:
    """Asking for OOS data without unlocking is an error, not a silent pass."""
    with pytest.raises(OutOfSampleLockedError):
        pairs.out_of_sample(prices)


def test_unlock_requires_a_reason(prices: pd.DataFrame) -> None:
    """An unlock with no stated reason is rejected, so the log is never empty."""
    with pytest.raises(OutOfSampleLockedError):
        pairs.out_of_sample(prices, unlock=True, reason="   ")


def test_unlock_returns_only_post_split_rows(prices: pd.DataFrame) -> None:
    """A legitimate unlock yields exactly the post-split slice."""
    oos = pairs.out_of_sample(prices, unlock=True, reason="unit test")
    assert oos.index.min().date() >= pairs.SPLIT_DATE
    assert oos.index.max().date() == prices.index.max().date()


def test_slices_partition_the_sample(prices: pd.DataFrame) -> None:
    """In-sample and out-of-sample together cover everything, with no overlap."""
    is_df = pairs.in_sample(prices)
    oos = pairs.out_of_sample(prices, unlock=True, reason="unit test")
    assert len(is_df) + len(oos) == len(prices)
    assert is_df.index.intersection(oos.index).empty


def test_unlock_is_recorded_in_the_registry(prices: pd.DataFrame) -> None:
    """Every unlock appends an event, so repeat peeking is visible afterwards."""
    before = len(registry.events(kind="oos_unlock"))
    pairs.out_of_sample(prices, unlock=True, reason="unit test: registry")
    after = registry.events(kind="oos_unlock")
    assert len(after) == before + 1
    assert "unit test: registry" in after[-1][3]


def test_empty_slice_raises(prices: pd.DataFrame) -> None:
    """A split outside the sample is a configuration error, not an empty frame."""
    with pytest.raises(PairsError):
        pairs.in_sample(prices, split=date(1990, 1, 1))


def test_secondary_study_unlock_is_logged_separately(prices: pd.DataFrame) -> None:
    """A control study's unlock must not inflate the main study's access count.

    Notes
    -----
    The number of times the main out-of-sample period was touched is the most
    load-bearing figure in the audit trail. A second study sharing the event
    kind would make it unreadable.
    """
    pairs.out_of_sample(prices, unlock=True, reason="main study")
    pairs.out_of_sample(prices, unlock=True, reason="control", study="kopep")

    assert len(registry.events(kind="oos_unlock")) == 1
    assert len(registry.events(kind="oos_unlock_kopep")) == 1


def test_secondary_study_still_requires_a_reason(prices: pd.DataFrame) -> None:
    """The lock is not weaker for being a control."""
    with pytest.raises(OutOfSampleLockedError):
        pairs.out_of_sample(prices, unlock=True, reason="", study="kopep")


def test_secondary_study_is_locked_by_default(prices: pd.DataFrame) -> None:
    """A control study gets its own lock, not an exemption."""
    with pytest.raises(OutOfSampleLockedError):
        pairs.out_of_sample(prices, study="kopep")
