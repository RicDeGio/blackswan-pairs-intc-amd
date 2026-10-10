"""Nasdaq short-interest data for the pair.

The source is Nasdaq's public quote API, which needs no key and no login:
``api.nasdaq.com/api/quote/<TICKER>/short-interest``. It covers Nasdaq-listed
tickers only, which is why the pair was chosen: both INTC and AMD qualify, so
both legs can be measured rather than one.

Notes
-----
Two properties of this data shape everything downstream.

**It is short.** The endpoint serves a rolling window of roughly twelve months,
24 fortnightly settlements. Against a spread whose half-life is measured in
decades, twelve months is not a sample, it is an anecdote. Every result here
has to be read with that in front of it.

**It is published late.** Short interest is settled on a date and published
about eight business days afterwards. Using the settlement date as if the
number were known then is a look-ahead error of exactly the kind this project
is about, so :func:`add_publication_dates` makes the lag explicit and the
tradeable analysis uses it.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from datetime import date

import pandas as pd

from .config import RAW_DIR

logger = logging.getLogger(__name__)

API = "https://api.nasdaq.com/api/quote/{ticker}/short-interest"

#: Nasdaq's browser-like header requirement. The endpoint returns 403 without it.
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

#: Business days between a settlement date and its publication. FINRA's
#: dissemination schedule is eight business days; the exact figure moves by a
#: day around holidays, so the tradeable analysis is not sensitive to it.
PUBLICATION_LAG_BDAYS = 8


class ShortInterestError(Exception):
    """Raised when short-interest data cannot be obtained or parsed."""


def fetch(ticker: str, timeout: int = 20) -> pd.DataFrame:
    """Download the short-interest table for one ticker.

    Parameters
    ----------
    ticker
        Nasdaq-listed symbol.
    timeout
        Socket timeout in seconds.

    Returns
    -------
    pd.DataFrame
        Indexed by settlement date, ascending, with columns ``shares_short``,
        ``avg_daily_volume`` and ``days_to_cover``.

    Raises
    ------
    ShortInterestError
        If the request fails, the response is not the expected shape, or the
        table is empty, which is what an NYSE-listed ticker returns.
    """
    req = urllib.request.Request(API.format(ticker=ticker), headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.load(resp)
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        raise ShortInterestError(f"request failed for {ticker}: {exc}") from exc

    table = (payload.get("data") or {}).get("shortInterestTable") or {}
    rows = table.get("rows")
    if not rows:
        raise ShortInterestError(
            f"no short-interest rows for {ticker}. The source covers "
            "Nasdaq-listed tickers only; an NYSE listing returns an empty table."
        )

    df = pd.DataFrame(rows)
    out = pd.DataFrame({
        "shares_short": df["interest"].str.replace(",", "").astype("int64"),
        "avg_daily_volume": df["avgDailyShareVolume"].str.replace(",", "").astype("int64"),
        "days_to_cover": df["daysToCover"].astype(float),
    })
    out.index = pd.to_datetime(df["settlementDate"], format="%m/%d/%Y")
    out.index.name = "settlement_date"
    out = out.sort_index()

    assert (out["shares_short"] > 0).all(), f"non-positive short interest for {ticker}"
    assert not out.index.has_duplicates, f"duplicate settlement dates for {ticker}"

    logger.info(
        "%s: %d settlements, %s to %s",
        ticker, len(out), out.index[0].date(), out.index[-1].date(),
    )
    return out


def load(tickers: tuple[str, str], refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Load short interest for both legs, via a local checkpoint.

    Parameters
    ----------
    tickers
        The two symbols.
    refresh
        Re-download even when a checkpoint exists.

    Returns
    -------
    dict of str to pd.DataFrame
        One frame per ticker.

    Notes
    -----
    Checkpointed because the endpoint serves a *rolling* window: re-running
    this next month would silently return a different twelve months and
    change every number in the phase. The pickle pins what was actually
    analysed.
    """
    path = RAW_DIR / f"short_interest_{'_'.join(tickers)}.pkl"
    if path.exists() and not refresh:
        data = pd.read_pickle(path)
        logger.info("reusing short-interest checkpoint %s", path.name)
        return data

    data = {t: fetch(t) for t in tickers}
    pd.to_pickle(data, path)
    logger.info("short-interest checkpoint -> %s", path.name)
    return data


def add_publication_dates(
    si: pd.DataFrame,
    lag_bdays: int = PUBLICATION_LAG_BDAYS,
) -> pd.DataFrame:
    """Attach the date each settlement actually became public.

    Parameters
    ----------
    si
        Frame indexed by settlement date.
    lag_bdays
        Business days between settlement and publication.

    Returns
    -------
    pd.DataFrame
        The same frame with a ``published`` column.

    Notes
    -----
    Anything that treats short interest as known on its settlement date is
    using information roughly eight business days before it existed. For a
    fortnightly series that is more than half a period of look-ahead, which is
    enough to manufacture a relationship out of nothing.
    """
    out = si.copy()
    out["published"] = out.index + pd.tseries.offsets.BDay(lag_bdays)
    return out


def relative_short_interest(
    si_a: pd.DataFrame,
    si_b: pd.DataFrame,
) -> pd.Series:
    """Log ratio of the two legs' short interest, on their common dates.

    Parameters
    ----------
    si_a, si_b
        Short-interest frames for the two legs.

    Returns
    -------
    pd.Series
        ``log(shares_short_a) - log(shares_short_b)``, indexed by settlement
        date.

    Raises
    ------
    ShortInterestError
        If the two legs share no settlement dates.

    Notes
    -----
    The pair analogue of the spread. The absolute level of short interest in
    one name mostly reflects its size and float; what could plausibly line up
    with a *relative* price dislocation is *relative* positioning.
    """
    import numpy as np

    idx = si_a.index.intersection(si_b.index)
    if idx.empty:
        raise ShortInterestError("the two legs share no settlement dates")
    out = np.log(si_a.loc[idx, "shares_short"]) - np.log(si_b.loc[idx, "shares_short"])
    out.name = "rel_short_interest"
    return out


def detectable_correlation(n: int, alpha: float = 0.05) -> float:
    """Smallest absolute correlation a sample of this size can resolve.

    Parameters
    ----------
    n
        Number of paired observations.
    alpha
        Two-sided significance level.

    Returns
    -------
    float
        The critical ``|r|`` at which a test of zero correlation is rejected.

    Raises
    ------
    ShortInterestError
        If ``n`` is too small for the test to be defined.

    Notes
    -----
    Inverts the usual ``t = r * sqrt(n - 2) / sqrt(1 - r^2)``. Reporting this
    alongside a null result is what separates "nothing of this size is here"
    from "nothing is here"; with 23 points only a very strong relationship
    could clear the bar, so a null is close to uninformative about weak ones.
    """
    from scipy import stats

    if n < 4:
        raise ShortInterestError(f"need at least 4 observations, got {n}")
    t = stats.t.ppf(1 - alpha / 2, df=n - 2)
    return float((t**2 / (t**2 + n - 2)) ** 0.5)


def first_settlement(si: dict[str, pd.DataFrame]) -> date:
    """Earliest settlement date shared by every leg."""
    return max(frame.index[0] for frame in si.values()).date()
