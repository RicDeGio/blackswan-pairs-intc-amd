"""Fill the local cache so tomorrow needs no network.

Run it once tonight:

    python scripts/download_data.py

Options:
    --quick               only the core ETF/index set (about 1 minute)
    --no-constituents     skip the S&P 500 / Nasdaq-100 single names
    --no-intraday         skip hourly bars
    --start 2000-01-01    override the history start date

Everything lands in data/raw/*.parquet and data/external/*.csv. Re-running is
safe and incremental: cached values are kept and only gaps are refetched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from bsq.config import EXTERNAL_DIR, RAW_DIR
from bsq.data import update_cache

ALL_FIELDS = ("open", "high", "low", "close", "volume")

# --------------------------------------------------------------------------
# what to download
# --------------------------------------------------------------------------
CORE = [
    # broad equity
    "SPY", "QQQ", "IWM", "DIA", "VTI", "EFA", "EEM", "VGK", "EWJ", "FXI",
    # bonds / credit
    "TLT", "IEF", "SHY", "LQD", "HYG", "TIP", "AGG", "BND", "EMB",
    # commodities / real assets
    "GLD", "SLV", "USO", "UNG", "DBC", "DBA", "VNQ", "XME", "COPX",
    # sectors
    "XLE", "XLF", "XLK", "XLV", "XLI", "XLP", "XLU", "XLB", "XLY", "XLC", "XLRE",
    # factors / styles
    "MTUM", "VLUE", "QUAL", "USMV", "SIZE", "IWD", "IWF", "SPLV", "SPHB",
    # vol / alternatives
    "VXX", "SVXY", "BTAL",
]

INDICES = [
    "^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX", "^VVIX", "^MOVE",
    "^TNX", "^FVX", "^IRX", "^TYX", "^STOXX50E", "^FTSE", "^N225", "^HSI",
    "^FCHI", "^GDAXI", "FTSEMIB.MI",
]

FX_CRYPTO = [
    "EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDCHF=X", "AUDUSD=X", "USDCAD=X",
    "DX-Y.NYB", "BTC-USD", "ETH-USD", "SOL-USD",
]

FUTURES = [
    "ES=F", "NQ=F", "YM=F", "RTY=F", "CL=F", "BZ=F", "NG=F",
    "GC=F", "SI=F", "HG=F", "ZN=F", "ZB=F", "ZC=F", "ZS=F", "ZW=F",
]

INTRADAY = ["SPY", "QQQ", "IWM", "TLT", "GLD", "^VIX", "BTC-USD", "ES=F"]

FRED = [
    "DGS10", "DGS2", "DGS3MO", "T10Y2Y", "T10Y3M",        # curve
    "FEDFUNDS", "DFF", "SOFR",                            # policy
    "CPIAUCSL", "CPILFESL", "PCEPILFE", "T5YIE", "T10YIE",  # inflation
    "UNRATE", "PAYEMS", "ICSA", "INDPRO", "UMCSENT",      # activity
    "GDPC1", "M2SL", "USREC",                             # macro / recession
    "VIXCLS", "BAMLH0A0HYM2", "BAMLC0A0CM", "NFCI", "STLFSI4",  # stress
    "DTWEXBGS", "DCOILWTICO", "WALCL",                    # dollar, oil, Fed BS
]


# --------------------------------------------------------------------------
# constituents
# --------------------------------------------------------------------------
def _yahooify(symbols) -> list[str]:
    """Yahoo writes share classes with a dash: BRK.B -> BRK-B."""
    out = []
    for s in symbols:
        s = str(s).strip().upper()
        if s and s != "NAN":
            out.append(s.replace(".", "-"))
    return sorted(set(out))


def _read_html(url: str) -> list:
    """Wikipedia rejects pandas' default user agent with a 403, so ask politely."""
    import io

    import requests

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        )
    }
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return pd.read_html(io.StringIO(resp.text))


def fetch_sp500() -> list[str]:
    tables = _read_html("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")
    for t in tables:
        if "Symbol" in t.columns and len(t) > 400:
            t.to_csv(EXTERNAL_DIR / "sp500_constituents.csv", index=False)
            return _yahooify(t["Symbol"])
    raise RuntimeError("could not find the S&P 500 table")


def fetch_nasdaq100() -> list[str]:
    tables = _read_html("https://en.wikipedia.org/wiki/Nasdaq-100")
    for t in tables:
        col = next((c for c in ("Ticker", "Symbol") if c in t.columns), None)
        if col and len(t) > 50:
            t.to_csv(EXTERNAL_DIR / "nasdaq100_constituents.csv", index=False)
            return _yahooify(t[col])
    raise RuntimeError("could not find the Nasdaq-100 table")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2005-01-01")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--no-constituents", action="store_true")
    ap.add_argument("--no-intraday", action="store_true")
    ap.add_argument("--no-macro", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    print(f"cache -> {RAW_DIR}")
    print(f"history from {args.start}\n")

    # 1. daily bars for the liquid universe -------------------------------
    daily = CORE + INDICES + FX_CRYPTO + FUTURES
    print(f"[1] daily OHLCV for {len(daily)} ETFs / indices / FX / futures")
    update_cache(daily, start=args.start, interval="1d", fields=ALL_FIELDS)

    # 2. single names ------------------------------------------------------
    if not args.quick and not args.no_constituents:
        sp: list[str] = []
        try:
            sp = fetch_sp500()
            print(f"\n[2] daily OHLCV for {len(sp)} S&P 500 members")
            update_cache(sp, start=args.start, interval="1d", fields=ALL_FIELDS)
        except Exception as exc:
            print(f"  S&P 500 download failed: {exc}")
        try:
            ndx = fetch_nasdaq100()
            extra = [t for t in ndx if t not in set(sp)]
            if extra:
                print(f"\n[2b] {len(extra)} extra Nasdaq-100 members")
                update_cache(extra, start=args.start, interval="1d", fields=ALL_FIELDS)
        except Exception as exc:
            print(f"  Nasdaq-100 download failed: {exc}")

    # 3. hourly bars (Yahoo keeps ~730 days) -------------------------------
    if not args.no_intraday:
        h_start = (dt.date.today() - dt.timedelta(days=725)).isoformat()
        print(f"\n[3] hourly bars from {h_start} for {len(INTRADAY)} symbols")
        try:
            update_cache(INTRADAY, start=h_start, interval="1h", fields=ALL_FIELDS)
        except Exception as exc:
            print(f"  hourly download failed: {exc}")

        print("\n[3b] 5-minute bars, last 55 days (SPY, QQQ)")
        m_start = (dt.date.today() - dt.timedelta(days=55)).isoformat()
        try:
            update_cache(["SPY", "QQQ"], start=m_start, interval="5m", fields=ALL_FIELDS)
        except Exception as exc:
            print(f"  5-minute download failed: {exc}")

    # 4. macro -------------------------------------------------------------
    if not args.no_macro:
        print(f"\n[4] {len(FRED)} FRED macro series")
        try:
            from pandas_datareader import data as pdr

            frames = []
            for s in FRED:
                try:
                    frames.append(pdr.DataReader(s, "fred", args.start))
                except Exception as exc:
                    print(f"  {s}: {exc}")
            if frames:
                macro = pd.concat(frames, axis=1).sort_index()
                macro.to_pickle(RAW_DIR / "macro_fred.pkl")
                print(f"  -> macro_fred.pkl: {macro.shape[0]} rows x {macro.shape[1]} cols")
        except Exception as exc:
            print(f"  macro download failed: {exc}")

    # 5. report ------------------------------------------------------------
    from bsq.data import cache_status

    print(f"\ndone in {time.time() - t0:.0f}s\n")
    print(cache_status().to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
