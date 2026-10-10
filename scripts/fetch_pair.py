"""Fetch the full daily history for the pre-registered pair and checkpoint it.

Run once at the start of the project::

    python scripts/fetch_pair.py

Writes two pickled checkpoints under ``data/raw/``:

``pair_<A>_<B>_raw.pkl``
    Exactly what Yahoo returned, both legs, no alignment, no cleaning. Kept so
    the parsing and validation steps can be re-run and inspected without
    hitting the network again.
``pair_<A>_<B>.pkl``
    The validated frame: two columns, inner-joined on date, no missing values,
    sorted, strictly positive. This is what the analysis reads.

Notes
-----
The pair gets its own cache files rather than being merged into the shared
597-ticker cache, which starts in 2005. Both legs here have history back to the
1980s, and widening the shared frame by four decades of columns that are NaN
for everything else would be wasteful and easy to misread later.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bsq.config import RAW_DIR, setup_logging  # noqa: E402
from bsq.pairs import PAIR  # noqa: E402

logger = logging.getLogger(__name__)


def fetch(tickers: tuple[str, str] = PAIR) -> pd.DataFrame:
    """Download the full adjusted daily close history for both legs.

    Parameters
    ----------
    tickers
        The two tickers to fetch.

    Returns
    -------
    pd.DataFrame
        Validated two-column frame, inner-joined on date.

    Raises
    ------
    SystemExit
        If Yahoo returns nothing usable for either leg.

    Notes
    -----
    ``auto_adjust=True``: prices are adjusted for splits *and* dividends, so the
    spread is built on a total-return basis. INTC has paid a material dividend
    for most of the sample and AMD has never paid one, so leaving dividends out
    would put a slow, entirely mechanical downward drift into the spread and
    make the hedge ratio absorb a cash flow rather than a price relationship.
    """
    a, b = tickers
    logger.info("downloading full daily history for %s and %s", a, b)

    raw = yf.download(
        [a, b],
        period="max",
        interval="1d",
        auto_adjust=True,
        progress=False,
        group_by="column",
    )
    if raw is None or raw.empty:
        raise SystemExit(f"yfinance returned nothing for {a}/{b}")

    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
    close = close[[a, b]]
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close.index.name = "date"

    raw_path = RAW_DIR / f"pair_{a}_{b}_raw.pkl"
    close.to_pickle(raw_path)
    logger.info("raw checkpoint -> %s (%d rows)", raw_path.name, len(close))

    for t in (a, b):
        n = int(close[t].notna().sum())
        first = close[t].first_valid_index()
        logger.info("  %-5s %6d observations, first %s", t, n, first.date())

    clean = close.dropna(how="any").sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]

    assert not clean.empty, "no overlapping dates between the two legs"
    assert (clean > 0).all().all(), "non-positive prices present"
    assert clean.index.is_monotonic_increasing, "index not sorted"

    dropped = len(close) - len(clean)
    logger.info(
        "validated: %d rows, %s -> %s (%d rows dropped for a missing leg)",
        len(clean), clean.index[0].date(), clean.index[-1].date(), dropped,
    )

    out_path = RAW_DIR / f"pair_{a}_{b}.pkl"
    clean.to_pickle(out_path)
    logger.info("validated checkpoint -> %s", out_path.name)
    return clean


if __name__ == "__main__":
    setup_logging()
    # Optional ticker pair on the command line, for the KO/PEP method control.
    if len(sys.argv) == 3:
        fetch((sys.argv[1].upper(), sys.argv[2].upper()))
    else:
        fetch()
