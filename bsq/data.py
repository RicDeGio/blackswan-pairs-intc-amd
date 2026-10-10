"""Market data with a local parquet cache.

The whole project speaks one dialect:

    prices   DataFrame, index = DatetimeIndex (tz-naive), columns = tickers
    returns  DataFrame, same shape, simple (not log) returns

Cache layout, one wide file per interval and field::

    data/raw/1d_close.pkl
    data/raw/1d_open.pkl
    data/raw/1h_close.pkl
    data/raw/macro_fred.pkl

load_prices reads the cache first and only hits the network for tickers that
are missing, so a cached project runs fine with no internet.

Why pickle and not parquet: Smart App Control on this machine blocks pyarrow's
DLLs, and the pure-Python fallback (fastparquet) is ~150x slower for no gain in
size. Pickle needs no compiled extension at all. ``export_parquet()`` is there
if you ever need to hand the cache to someone else.
"""
from __future__ import annotations

import warnings
from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd

from .config import DEFAULT_START, EXTERNAL_DIR, RAW_DIR

FIELDS = ("open", "high", "low", "close", "volume")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _as_list(tickers) -> list[str]:
    if tickers is None:
        return []
    if isinstance(tickers, str):
        return [tickers]
    return list(tickers)


def _cache_path(interval: str, field: str):
    return RAW_DIR / f"{interval}_{field.lower()}.pkl"


def _read_cache(path) -> pd.DataFrame:
    """Read a cache file, accepting either format."""
    from pathlib import Path

    path = Path(path)
    if path.exists():
        if path.suffix == ".pkl":
            return pd.read_pickle(path)
        return pd.read_parquet(path)
    # tolerate a cache written in the other format
    twin = path.with_suffix(".parquet" if path.suffix == ".pkl" else ".pkl")
    if twin.exists():
        return _read_cache(twin)
    return pd.DataFrame()


def _write_cache(df: pd.DataFrame, path) -> None:
    from pathlib import Path

    path = Path(path)
    if path.suffix == ".pkl":
        df.to_pickle(path)
    else:
        df.to_parquet(path)


def _cache_exists(interval: str, field: str) -> bool:
    p = _cache_path(interval, field)
    return p.exists() or p.with_suffix(".parquet").exists()


def _tz_naive(df: pd.DataFrame) -> pd.DataFrame:
    """Drop timezone info so frames from different sources can be joined."""
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    out = df.copy()
    out.index = idx
    return out


def _extract_field(raw: pd.DataFrame, field: str, tickers: Sequence[str]) -> pd.DataFrame:
    """Pull one field out of whatever shape yfinance returned.

    yfinance has changed its column layout several times; this copes with a
    MultiIndex in either order and with the flat single-ticker frame.
    """
    want = field.capitalize()
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = set(raw.columns.get_level_values(0))
        lvl1 = set(raw.columns.get_level_values(1))
        if want in lvl0:
            out = raw.xs(want, axis=1, level=0)
        elif want in lvl1:
            out = raw.xs(want, axis=1, level=1)
        else:
            return pd.DataFrame(index=raw.index)
    else:
        if want not in raw.columns:
            return pd.DataFrame(index=raw.index)
        out = raw[[want]].copy()
        out.columns = list(tickers)[:1]
    return out.loc[:, ~out.columns.duplicated()]


# --------------------------------------------------------------------------
# download / cache
# --------------------------------------------------------------------------
def update_cache(
    tickers,
    start: str = DEFAULT_START,
    end: str | None = None,
    interval: str = "1d",
    fields: Iterable[str] = ("close",),
    chunk_size: int = 40,
    auto_adjust: bool = True,
    verbose: bool = True,
) -> dict:
    """Download tickers from Yahoo and merge them into the parquet cache.

    Existing cached values are kept; new tickers and new dates are added.
    Returns a dict of field -> number of columns now in that cache file.
    """
    import yfinance as yf

    tickers = _as_list(tickers)
    fields = [f.lower() for f in fields]
    if not tickers:
        return {}

    collected = {f: [] for f in fields}

    for i in range(0, len(tickers), chunk_size):
        chunk = tickers[i : i + chunk_size]
        if verbose:
            print(f"  downloading {i + 1}-{i + len(chunk)} / {len(tickers)} ...", flush=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            raw = yf.download(
                chunk,
                start=start,
                end=end,
                interval=interval,
                auto_adjust=auto_adjust,
                progress=False,
                threads=True,
            )
        if raw is None or len(raw) == 0:
            if verbose:
                print("    (nothing returned)")
            continue
        raw = _tz_naive(raw)
        for f in fields:
            part = _extract_field(raw, f, chunk)
            if not part.empty:
                collected[f].append(part)

    out_summary = {}
    for f in fields:
        if not collected[f]:
            continue
        new = pd.concat(collected[f], axis=1)
        new = new.loc[:, ~new.columns.duplicated()]
        new = new.apply(pd.to_numeric, errors="coerce")
        new = new.dropna(axis=1, how="all").sort_index()
        if new.empty:
            continue

        path = _cache_path(interval, f)
        old = _read_cache(path)
        if not old.empty:
            merged = new.combine_first(old)
            merged = merged.reindex(columns=sorted(set(old.columns) | set(new.columns)))
        else:
            merged = new.reindex(columns=sorted(new.columns))
        _write_cache(merged.sort_index(), path)
        out_summary[f] = merged.shape[1]
        if verbose:
            print(f"  -> {path.name}: {merged.shape[0]} rows x {merged.shape[1]} cols")

    return out_summary


# --------------------------------------------------------------------------
# load
# --------------------------------------------------------------------------
def load_prices(
    tickers=None,
    start: str | None = None,
    end: str | None = None,
    field: str = "close",
    interval: str = "1d",
    download_missing: bool = True,
    dropna: str = "all",
    min_obs: int = 0,
) -> pd.DataFrame:
    """Load prices from the cache, downloading anything missing.

    Parameters
    ----------
    tickers
        One ticker, a list, or None for everything in the cache.
    dropna
        "all" drops all-empty rows, "any" keeps only fully populated rows
        (use it when you need a strictly rectangular panel), "none" leaves
        the frame untouched.
    min_obs
        Drop columns with fewer than this many observations in the window.
    """
    path = _cache_path(interval, field)
    cached = _read_cache(path)
    want = _as_list(tickers)

    if want and download_missing:
        missing = [t for t in want if t not in cached.columns]
        if missing:
            print(f"not cached, downloading: {missing}")
            update_cache(
                missing,
                start=start or DEFAULT_START,
                end=end,
                interval=interval,
                fields=(field,),
                verbose=False,
            )
            cached = _read_cache(path)

    if cached.empty:
        raise FileNotFoundError(
            f"No cached data at {path}. Run: python scripts/download_data.py"
        )

    out = cached
    if want:
        have = [t for t in want if t in out.columns]
        absent = [t for t in want if t not in out.columns]
        if absent:
            print(f"warning: no data for {absent}")
        if not have:
            raise KeyError(f"None of {want} are available in {path.name}")
        out = out[have]

    if start or end:
        out = out.loc[start:end]
    out = out.apply(pd.to_numeric, errors="coerce")

    if min_obs:
        out = out.loc[:, out.notna().sum() >= min_obs]
    if dropna == "all":
        out = out.dropna(how="all")
    elif dropna == "any":
        out = out.dropna(how="any")
    return out.sort_index()


def to_returns(prices, log: bool = False):
    """Simple (or log) returns. The first, all-NaN row is dropped."""
    if log:
        out = np.log(prices).diff()
    else:
        out = prices.pct_change(fill_method=None)
    return out.iloc[1:]


def load_returns(tickers=None, log: bool = False, **kwargs) -> pd.DataFrame:
    """Shorthand for to_returns(load_prices(...))."""
    return to_returns(load_prices(tickers, **kwargs), log=log)


def load_macro(series=None, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """Load cached FRED macro series (see scripts/download_data.py)."""
    df = _read_cache(RAW_DIR / "macro_fred.pkl")
    if df.empty:
        raise FileNotFoundError("macro cache missing. Run: python scripts/download_data.py")
    if series is not None:
        keep = [s for s in _as_list(series) if s in df.columns]
        df = df[keep]
    if start or end:
        df = df.loc[start:end]
    return df


def universe(name: str = "sp500") -> pd.DataFrame:
    """Load a cached index membership table (sp500 / nasdaq100)."""
    path = EXTERNAL_DIR / f"{name}_constituents.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing. Run: python scripts/download_data.py")
    return pd.read_csv(path)


def available_tickers(interval: str = "1d", field: str = "close") -> list[str]:
    """What is already in the cache - no network needed."""
    df = _read_cache(_cache_path(interval, field))
    return sorted(df.columns.tolist()) if not df.empty else []


def cache_status() -> pd.DataFrame:
    """One row per cache file: shape and date range. Run this first thing."""
    rows = []
    files = sorted(list(RAW_DIR.glob("*.pkl")) + list(RAW_DIR.glob("*.parquet")))
    for p in files:
        try:
            df = _read_cache(p)
            rows.append(
                {
                    "file": p.name,
                    "rows": len(df),
                    "cols": df.shape[1],
                    "start": str(df.index.min())[:16],
                    "end": str(df.index.max())[:16],
                    "mb": round(p.stat().st_size / 1e6, 1),
                }
            )
        except Exception as exc:  # diagnostics only
            rows.append({"file": p.name, "rows": -1, "cols": -1, "start": str(exc)[:40]})
    return pd.DataFrame(rows)


def export_parquet(out_dir=None) -> list[str]:
    """Rewrite the whole cache as parquet, e.g. to share it with a teammate.

    Slow (fastparquet is the only working engine here) but portable.
    """
    out = RAW_DIR if out_dir is None else __import__("pathlib").Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for p in sorted(RAW_DIR.glob("*.pkl")):
        df = _read_cache(p)
        if df.empty:
            continue
        target = out / (p.stem + ".parquet")
        df.to_parquet(target)
        written.append(str(target))
        print(f"  -> {target.name}")
    return written


def align(*frames, how: str = "inner") -> list:
    """Align any number of frames/series on their common index."""
    frames = [f for f in frames if f is not None]
    if not frames:
        return []
    idx = frames[0].index
    for f in frames[1:]:
        idx = idx.intersection(f.index) if how == "inner" else idx.union(f.index)
    idx = idx.sort_values()
    return [f.reindex(idx) for f in frames]
