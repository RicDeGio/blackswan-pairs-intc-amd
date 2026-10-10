"""Pair loading with a hard out-of-sample lock.

The out-of-sample period is not protected by good intentions here. The loader
physically truncates the price history at the pre-registered split date, and
asking for anything past it raises :class:`OutOfSampleLockedError` unless the
caller unlocks it explicitly. The unlock writes a timestamped row to the
experiment registry, so the moment the OOS period was first touched is part of
the deliverable and can be compared against the moment the in-sample
configuration was frozen.

See ``PREREGISTRATION.md`` for the split date and the reasoning behind it.
"""
from __future__ import annotations

import logging
from datetime import date

import numpy as np
import pandas as pd

from . import registry
from .config import RAW_DIR
from .data import load_prices

logger = logging.getLogger(__name__)

#: Pre-registered pair. Fixed in ``PREREGISTRATION.md`` before any data was loaded.
PAIR: tuple[str, str] = ("INTC", "AMD")

#: First day of the out-of-sample period. Everything strictly before this date
#: is in-sample. Fixed in ``PREREGISTRATION.md`` before the data start date was
#: known, so sample length could not influence where the split falls.
SPLIT_DATE: date = date(2015, 1, 1)


class PairsError(Exception):
    """Base class for failures specific to this project's pair pipeline."""


class OutOfSampleLockedError(PairsError):
    """Raised when out-of-sample data is requested without an explicit unlock.

    Notes
    -----
    This exists to make peeking at the out-of-sample period an action that has
    to be taken deliberately and is recorded when taken, rather than something
    that can happen by passing a wider date range by accident.
    """


class DataFetchError(PairsError):
    """Raised when the price history for the pair cannot be obtained."""


class StaleDataError(PairsError):
    """Raised when the loaded history ends well before the requested ``as_of``."""


def load_pair(
    tickers: tuple[str, str] = PAIR,
    as_of: date | None = None,
    start: str | None = None,
    max_staleness_days: int = 7,
) -> pd.DataFrame:
    """Load the full daily close history for the pair, up to ``as_of``.

    Parameters
    ----------
    tickers
        The two tickers, in the order ``(dependent, independent)`` for the
        Phase 2 regression.
    as_of
        Temporal cutoff. Rows with ``index > as_of`` are dropped before the
        frame is returned, so no caller can see data published after the date
        it claims to be making a decision on. ``None`` means today.
    start
        Earliest date to keep. ``None`` keeps the full available history.
    max_staleness_days
        How far behind ``as_of`` the last observation may fall before this is
        treated as a data problem rather than a weekend.

    Returns
    -------
    pd.DataFrame
        Two columns, named after ``tickers``, indexed by date, with rows where
        either leg is missing dropped.

    Raises
    ------
    DataFetchError
        If either leg comes back empty or a column is missing entirely.
    StaleDataError
        If the last observation is more than ``max_staleness_days`` before
        ``as_of``.

    Notes
    -----
    Reads the dedicated checkpoint written by ``scripts/fetch_pair.py``, which
    holds the full history back to 1980, and falls back to the shared ticker
    cache (which only starts in 2005) if that checkpoint is absent.

    The ``as_of`` filter is applied as the first operation on the frame, before
    any alignment or dropping, so that the cutoff cannot be defeated by a later
    step reindexing against a longer series.
    """
    as_of = as_of or date.today()
    a, b = tickers

    checkpoint = RAW_DIR / f"pair_{a}_{b}.pkl"
    if checkpoint.exists():
        raw = pd.read_pickle(checkpoint)
        logger.debug("loaded pair checkpoint %s", checkpoint.name)
    else:
        logger.warning(
            "pair checkpoint %s not found, falling back to the shared cache "
            "(starts 2005). Run scripts/fetch_pair.py for the full history.",
            checkpoint.name,
        )
        raw = load_prices([a, b], start=start)

    if raw is None or raw.empty:
        raise DataFetchError(f"no price history returned for {a}/{b}")

    missing = [t for t in tickers if t not in raw.columns]
    if missing:
        raise DataFetchError(f"missing column(s) in price history: {missing}")

    df = raw.loc[raw.index.date <= as_of, [a, b]].dropna(how="any")
    if start is not None:
        df = df.loc[df.index >= pd.Timestamp(start)]
    if df.empty:
        raise DataFetchError(f"price history for {a}/{b} is empty at as_of={as_of}")

    gap = (as_of - df.index[-1].date()).days
    if gap > max_staleness_days:
        raise StaleDataError(
            f"last observation {df.index[-1].date()} is {gap} days before "
            f"as_of={as_of} (limit {max_staleness_days})"
        )

    assert df.index.is_monotonic_increasing, "price index is not sorted"
    assert not df.index.has_duplicates, "price index contains duplicate dates"
    assert (df > 0).all().all(), "non-positive prices present; log prices would fail"

    logger.info(
        "loaded %s/%s: %d rows, %s -> %s",
        a, b, len(df), df.index[0].date(), df.index[-1].date(),
    )
    return df


def in_sample(prices: pd.DataFrame, split: date = SPLIT_DATE) -> pd.DataFrame:
    """Truncate to the in-sample period.

    Parameters
    ----------
    prices
        Date-indexed frame, typically from :func:`load_pair`.
    split
        First day of the out-of-sample period.

    Returns
    -------
    pd.DataFrame
        Rows strictly before ``split``.

    Raises
    ------
    PairsError
        If the truncation leaves nothing, which means the split date and the
        sample do not overlap as expected.
    """
    out = prices.loc[prices.index.date < split]
    if out.empty:
        raise PairsError(f"in-sample slice is empty for split={split}")
    logger.info(
        "in-sample: %d rows, %s -> %s",
        len(out), out.index[0].date(), out.index[-1].date(),
    )
    return out


def out_of_sample(
    prices: pd.DataFrame,
    split: date = SPLIT_DATE,
    unlock: bool = False,
    reason: str = "",
    study: str = "",
) -> pd.DataFrame:
    """Truncate to the out-of-sample period. Locked by default.

    Parameters
    ----------
    prices
        Date-indexed frame, typically from :func:`load_pair`.
    split
        First day of the out-of-sample period.
    unlock
        Must be ``True`` to receive the data. Leaving it ``False`` is the
        normal state for the whole research phase.
    reason
        Required when ``unlock`` is ``True``: what has been frozen, and why the
        unlock is happening now. Stored in the registry alongside the timestamp.
    study
        Optional suffix identifying a secondary study, e.g. ``"kopep"``. The
        unlock is then logged as ``oos_unlock_kopep`` instead of
        ``oos_unlock``. Two studies sharing one event kind would make the main
        study's access count unreadable, and that count is the single most
        load-bearing number in the audit trail.

    Returns
    -------
    pd.DataFrame
        Rows on or after ``split``.

    Raises
    ------
    OutOfSampleLockedError
        If ``unlock`` is ``False``, or if ``unlock`` is ``True`` without a
        ``reason``.
    PairsError
        If the truncation leaves nothing.

    Notes
    -----
    The unlock is logged on every call, including repeat calls. A second
    ``oos_unlock`` row in the registry is itself informative: it means the
    out-of-sample period was revisited, and the writeup should say why.
    """
    if not unlock:
        raise OutOfSampleLockedError(
            f"out-of-sample data (from {split}) is locked. Freeze the in-sample "
            "configuration first, then call with unlock=True and a reason. "
            "The unlock is timestamped in outputs/experiments.sqlite."
        )
    if not reason.strip():
        raise OutOfSampleLockedError(
            "unlock=True requires a reason describing what was frozen before unlocking"
        )

    kind = f"oos_unlock_{study}" if study else "oos_unlock"
    prior = len(registry.events(kind=kind))
    registry.log_event(
        kind,
        f"split={split} reason={reason.strip()}"
        + (f" (repeat unlock #{prior + 1})" if prior else ""),
    )
    if prior:
        logger.warning(
            "out-of-sample unlocked again (unlock #%d) - this must be disclosed",
            prior + 1,
        )

    out = prices.loc[prices.index.date >= split]
    if out.empty:
        raise PairsError(f"out-of-sample slice is empty for split={split}")
    logger.info(
        "out-of-sample UNLOCKED: %d rows, %s -> %s",
        len(out), out.index[0].date(), out.index[-1].date(),
    )
    return out


def returns(prices: pd.DataFrame, log: bool = False) -> pd.DataFrame:
    """Daily simple or log returns for both legs.

    Parameters
    ----------
    prices
        Two-column price frame.
    log
        Return log differences instead of simple percentage changes.

    Returns
    -------
    pd.DataFrame
        Same columns as ``prices``, one row shorter (the first is dropped).
    """
    out = np.log(prices).diff() if log else prices.pct_change()
    return out.dropna(how="any")


def rolling_correlation(prices: pd.DataFrame, window: int = 120) -> pd.Series:
    """Compute the rolling correlation between the two legs' daily returns.

    Parameters
    ----------
    prices
        Two-column price frame.
    window
        Lookback in trading days.

    Returns
    -------
    pd.Series
        Correlation at each date, computed on the trailing ``window`` days,
        indexed by date with the leading incomplete window dropped.

    Raises
    ------
    PairsError
        If the sample is shorter than the window.
    """
    if len(prices) <= window:
        raise PairsError(f"need more than {window} rows, got {len(prices)}")
    a, b = prices.columns[:2]
    rets = returns(prices)
    corr = rets[a].rolling(window).corr(rets[b]).dropna()
    assert corr.between(-1.0, 1.0).all(), "correlation outside [-1, 1]"
    return corr


def correlation_by_decade(prices: pd.DataFrame) -> pd.DataFrame:
    """Return correlation of the two legs' daily returns, decade by decade.

    Parameters
    ----------
    prices
        Two-column price frame.

    Returns
    -------
    pd.DataFrame
        Indexed by decade label, with columns ``corr``, ``n_days``, and the
        annualised return of each leg over that decade.

    Notes
    -----
    Decades are a blunt instrument, but they answer the Phase 1 question
    ("does the relationship visibly drift over the decades?") in a form a
    reader can scan in one pass, which a 46-year rolling line does not.
    """
    a, b = prices.columns[:2]
    rets = returns(prices)
    rows = []
    for decade, chunk in rets.groupby((rets.index.year // 10) * 10):
        px = prices.loc[chunk.index[0] : chunk.index[-1]]
        years = (px.index[-1] - px.index[0]).days / 365.25
        rows.append({
            "decade": f"{decade}s",
            "corr": chunk[a].corr(chunk[b]),
            "n_days": len(chunk),
            f"{a}_cagr": (px[a].iloc[-1] / px[a].iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan,
            f"{b}_cagr": (px[b].iloc[-1] / px[b].iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan,
        })
    return pd.DataFrame(rows).set_index("decade")
