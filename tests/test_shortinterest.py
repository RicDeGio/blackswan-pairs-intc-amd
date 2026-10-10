"""Tests for the short-interest helpers.

The parsing and the publication lag are what could silently corrupt Phase 4,
so those are what is covered. The network call itself is not tested here;
the checkpoint pins the data that was actually analysed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bsq import shortinterest as si
from bsq.shortinterest import ShortInterestError


@pytest.fixture
def frame() -> pd.DataFrame:
    """Return a short-interest frame on fortnightly settlements."""
    idx = pd.to_datetime(["2026-01-15", "2026-01-30", "2026-02-13", "2026-02-27"])
    return pd.DataFrame(
        {
            "shares_short": [100_000, 110_000, 99_000, 120_000],
            "avg_daily_volume": [50_000, 52_000, 48_000, 51_000],
            "days_to_cover": [2.0, 2.1, 2.06, 2.35],
        },
        index=pd.DatetimeIndex(idx, name="settlement_date"),
    )


def test_publication_date_is_eight_business_days_later(frame: pd.DataFrame) -> None:
    """Short interest is not knowable on its settlement date."""
    out = si.add_publication_dates(frame)
    first = out.index[0]
    assert out["published"].iloc[0] == first + pd.tseries.offsets.BDay(8)
    assert (out["published"] > out.index).all()


def test_publication_lag_exceeds_half_a_fortnight(frame: pd.DataFrame) -> None:
    """Eight business days is more than half the gap between settlements.

    Notes
    -----
    This is why the lag cannot be waved away: treating settlement as the
    knowledge date leaks more than half a period of future information into
    a fortnightly series.
    """
    out = si.add_publication_dates(frame)
    gap_days = (out.index[1] - out.index[0]).days
    lag_days = (out["published"].iloc[0] - out.index[0]).days
    assert lag_days > gap_days / 2


def test_relative_short_interest_is_a_log_ratio(frame: pd.DataFrame) -> None:
    """The pair analogue of the spread."""
    other = frame.copy()
    other["shares_short"] = [50_000, 50_000, 50_000, 50_000]
    rel = si.relative_short_interest(frame, other)
    expected = np.log(frame["shares_short"]) - np.log(other["shares_short"])
    pd.testing.assert_series_equal(rel, expected, check_names=False)


def test_relative_uses_only_common_dates(frame: pd.DataFrame) -> None:
    """Legs with partly different settlement grids align on the overlap."""
    other = frame.iloc[1:].copy()
    rel = si.relative_short_interest(frame, other)
    assert len(rel) == 3
    assert rel.index.equals(other.index)


def test_disjoint_dates_raise(frame: pd.DataFrame) -> None:
    """No overlap is an error, not an empty series nobody notices."""
    other = frame.copy()
    other.index = other.index + np.timedelta64(1000, "D")
    with pytest.raises(ShortInterestError, match="no settlement dates"):
        si.relative_short_interest(frame, other)


@pytest.mark.parametrize(
    ("n", "expected"),
    [(23, 0.413), (30, 0.361), (100, 0.197)],
)
def test_detectable_correlation_matches_published_critical_values(
    n: int, expected: float
) -> None:
    """Critical |r| at alpha=0.05, checked against standard tables."""
    assert si.detectable_correlation(n) == pytest.approx(expected, abs=0.002)


def test_detectable_correlation_shrinks_with_sample_size() -> None:
    """More data resolves smaller effects."""
    assert si.detectable_correlation(23) > si.detectable_correlation(200)


def test_tiny_sample_raises() -> None:
    """Three points cannot support the test."""
    with pytest.raises(ShortInterestError, match="at least 4"):
        si.detectable_correlation(3)
