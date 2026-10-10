"""Central paths and constants.

Import from here instead of hardcoding paths, so every notebook and script
writes to the same place.
"""
from __future__ import annotations

import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EXTERNAL_DIR = DATA_DIR / "external"
OUTPUT_DIR = ROOT / "outputs"
FIG_DIR = OUTPUT_DIR / "figures"
TABLE_DIR = OUTPUT_DIR / "tables"

for _d in (RAW_DIR, EXTERNAL_DIR, FIG_DIR, TABLE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Annualisation factors by bar size.
PERIODS_PER_YEAR = {
    "1d": 252,
    "1wk": 52,
    "1mo": 12,
    "1h": 252 * 7,
    "60m": 252 * 7,
    "30m": 252 * 13,
    "15m": 252 * 26,
    "5m": 252 * 78,
    "1m": 252 * 390,
}

TRADING_DAYS = 252
DEFAULT_START = "2005-01-01"
DEFAULT_COST_BPS = 5.0  # one-way cost in basis points of traded notional
RF_ANNUAL = 0.0


def periods_per_year(interval: str = "1d") -> int:
    """Bars per year for a yfinance-style interval string."""
    return PERIODS_PER_YEAR.get(interval, TRADING_DAYS)


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging for notebooks and scripts.

    Parameters
    ----------
    level
        Threshold for the root logger, e.g. ``logging.INFO``.

    Notes
    -----
    Uses ``rich`` when it is installed, falling back to the stdlib handler
    otherwise, so a missing optional dependency never stops a run. Call this
    once at the top of a notebook; modules themselves only ever call
    ``logging.getLogger(__name__)`` and never configure handlers.
    """
    try:
        from rich.logging import RichHandler

        handlers: list[logging.Handler] = [RichHandler(rich_tracebacks=True, show_path=False)]
        fmt = "%(message)s"
    except ImportError:
        handlers = [logging.StreamHandler()]
        fmt = "%(asctime)s %(levelname)-7s %(name)s | %(message)s"

    logging.basicConfig(level=level, format=fmt, datefmt="%H:%M:%S", handlers=handlers, force=True)
    for noisy in ("yfinance", "urllib3", "kaleido", "choreographer", "logistro", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
