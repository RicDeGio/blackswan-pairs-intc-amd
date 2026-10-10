"""Data quality audit of the pair's price history.

Run::

    python scripts/data_quality.py

Writes ``outputs/tables/data_quality.md`` and logs a ``data_quality_scan``
event to the experiment registry.

Notes
-----
**This runs on the full sample, including the out-of-sample period, and that is
a deliberate choice that has to be disclosed.**

The alternative -- auditing only the in-sample period -- would mean discovering
a data defect in the out-of-sample years *after* unlocking, at which point
there is no clean way to react to it: fixing the data and re-running would be
optimising on out-of-sample, and not fixing it would mean reporting a number
built on bad inputs.

What is inspected here is strictly mechanical: index structure, calendar gaps,
stale quotes, non-positive prices, unadjusted-split signatures, and the size of
the largest daily moves. No spread, no hedge ratio, no signal, no performance
statistic of any kind is computed on the out-of-sample period. Nothing learned
here can be used to choose a parameter, because no parameter appears.

The audit does not call ``pairs.out_of_sample()`` and so does not consume the
unlock. It reads the checkpoint file directly and records a separate
``data_quality_scan`` event, so the registry distinguishes "looked at the data's
integrity" from "looked at the data's performance".
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bsq import registry  # noqa: E402
from bsq.config import RAW_DIR, TABLE_DIR, setup_logging  # noqa: E402
from bsq.pairs import PAIR, SPLIT_DATE  # noqa: E402

logger = logging.getLogger(__name__)

#: Daily moves beyond this are inspected by hand rather than trusted.
EXTREME_MOVE = 0.25

#: Split ratios that leave a recognisable one-day footprint if unadjusted.
SPLIT_RATIOS = {"2:1": 0.5, "3:1": 1 / 3, "3:2": 2 / 3, "1:2 reverse": 2.0}

#: How close to an exact split ratio a day must land to be flagged. Corporate
#: actions are exact, so this is tight on purpose.
SPLIT_TOLERANCE = 0.003

#: A price repeated for this many consecutive sessions is treated as stale.
STALE_RUN = 5


class Audit:
    """Collector for audit findings, so the script reports rather than asserts.

    Notes
    -----
    A failed ``assert`` stops at the first problem. An audit should list every
    problem it finds in one pass, which is what this exists for; the hard
    invariants that must never be violated are still plain asserts.
    """

    def __init__(self) -> None:
        self.rows: list[dict[str, str]] = []

    def record(self, check: str, passed: bool, detail: str) -> None:
        """Record one check's outcome."""
        self.rows.append({
            "check": check,
            "result": "PASS" if passed else "LOOK",
            "detail": detail,
        })
        logger.log(
            logging.INFO if passed else logging.WARNING,
            "%-34s %s  %s", check, "PASS" if passed else "LOOK", detail,
        )

    def table(self) -> pd.DataFrame:
        """Return the findings as a frame."""
        return pd.DataFrame(self.rows)


def audit(px: pd.DataFrame, raw: pd.DataFrame) -> Audit:
    """Run every data quality check on the pair.

    Parameters
    ----------
    px
        The validated two-column price frame the analysis uses.
    raw
        The pre-cleaning frame, straight from the download.

    Returns
    -------
    Audit
        Collected findings, one row per check.
    """
    a, b = px.columns[:2]
    au = Audit()

    # --- structure --------------------------------------------------------
    au.record(
        "index is sorted", bool(px.index.is_monotonic_increasing),
        f"{px.index[0].date()} to {px.index[-1].date()}",
    )
    dupes = px.index.duplicated().sum()
    au.record("no duplicate dates", dupes == 0, f"{dupes} duplicated index entries")

    au.record(
        "no missing values", not px.isna().any().any(),
        f"{int(px.isna().sum().sum())} NaNs across {px.size} cells",
    )

    dropped = len(raw) - len(px)
    au.record(
        "no rows lost to a one-sided quote", dropped == 0,
        f"{dropped} rows in the raw download had one leg missing",
    )

    weekend = px.index[px.index.dayofweek >= 5]
    au.record(
        "no weekend timestamps", len(weekend) == 0,
        f"{len(weekend)} rows fall on a Saturday or Sunday",
    )

    # --- levels -----------------------------------------------------------
    au.record(
        "all prices strictly positive", bool((px > 0).all().all()),
        f"min {a} {px[a].min():.4f}, min {b} {px[b].min():.4f}",
    )

    # --- calendar gaps ----------------------------------------------------
    expected = pd.bdate_range(px.index[0], px.index[-1])
    missing = expected.difference(px.index)
    coverage = 100 * len(px) / len(expected)
    # US markets close roughly 9-10 days a year beyond weekends, so ~96-97%
    # coverage of the business-day grid is normal and anything below ~93% is not.
    au.record(
        "business-day coverage is normal", coverage > 93.0,
        f"{len(px)} of {len(expected)} weekdays present ({coverage:.1f}%), "
        f"{len(missing)} absent",
    )

    gaps = pd.Series(px.index).diff().dt.days.dropna()
    long_gaps = gaps[gaps > 5]
    worst = ""
    if len(long_gaps):
        k = int(long_gaps.idxmax())
        worst = (
            f"longest {int(long_gaps.max())} calendar days at "
            f"{px.index[k - 1].date()} -> {px.index[k].date()}"
        )
    au.record(
        "no unexplained multi-week gap", long_gaps.max() < 15 if len(long_gaps) else True,
        f"{len(long_gaps)} gaps beyond 5 calendar days. {worst}",
    )

    # --- stale quotes -----------------------------------------------------
    for t in (a, b):
        same = (px[t].diff() == 0).astype(int)
        runs = same.groupby((same == 0).cumsum()).cumsum()
        au.record(
            f"{t} not stale", int(runs.max()) < STALE_RUN,
            f"longest run of identical closes: {int(runs.max()) + 1} sessions",
        )

    # --- returns ----------------------------------------------------------
    rets = px.pct_change().dropna()
    for t in (a, b):
        ex = rets[t][rets[t].abs() > EXTREME_MOVE]
        au.record(
            f"{t} extreme moves are plausible", len(ex) < 40,
            f"{len(ex)} days beyond +/-{EXTREME_MOVE:.0%}, "
            f"worst {ex.abs().max():.1%}" if len(ex) else "none",
        )

    # An unadjusted split shows up as a single day whose price ratio sits
    # almost exactly on a split ratio -- a corporate action is exact, so the
    # tolerance is tight. A loose tolerance catches ordinary crashes instead:
    # at 2% it flagged AMD's -32.4% profit warning of 2002-10-03 (ratio 0.6760
    # against an exact 2/3 of 0.6667) as a possible 3:2 split.
    for t in (a, b):
        ratio = px[t] / px[t].shift(1)
        hits = []
        for label, r in SPLIT_RATIOS.items():
            mask = (ratio - r).abs() < SPLIT_TOLERANCE * r
            for d in ratio.index[mask]:
                other = b if t == a else a
                hits.append(f"{d.date()} {label} ({t} x{ratio[d]:.4f}, "
                            f"{other} x{(px[other][d] / px[other].shift(1)[d]):.4f})")
        au.record(
            f"{t} no unadjusted-split footprint", len(hits) == 0,
            "; ".join(hits[:4]) if hits
            else f"no day lands within {SPLIT_TOLERANCE:.1%} of a split ratio",
        )

    # Days where both legs closed exactly unchanged. Not a defect in itself:
    # before decimalisation in 2001, US stocks traded in eighths and sixteenths,
    # so an unchanged close was common. The check is whether they are
    # concentrated in that era (expected) or scattered through modern data
    # (which would suggest a stale feed or filled holidays).
    zero_rows = rets[(rets == 0).all(axis=1)]
    by_decade = zero_rows.groupby((zero_rows.index.year // 10) * 10).size()
    modern = int(by_decade.loc[by_decade.index >= 2000].sum()) if len(by_decade) else 0
    au.record(
        "unchanged-close days are pre-decimalisation", modern < 10,
        f"{len(zero_rows)} days with both legs flat: "
        + ", ".join(f"{d}s {n}" for d, n in by_decade.items())
        + f". {modern} after 2000",
    )

    # How coarse the price grid is, relative to how much the stock moves in a
    # day. This is what decides whether 1980s quantisation could drive a
    # z-score signal, and the answer has to be a number, not a shrug.
    for t in (a, b):
        early = px.loc[:"1989-12-31", t]
        step = early.diff().abs()
        step = step[step > 1e-12]
        tick_pct = 100 * step.min() / early.mean()
        daily_pct = 100 * rets.loc[:"1989-12-31", t].std()
        au.record(
            f"{t} 1980s tick is small against daily vol", tick_pct < daily_pct / 4,
            f"smallest price step {tick_pct:.3f}% of the mean price "
            f"vs {daily_pct:.2f}% daily sd, a ratio of 1:{daily_pct / tick_pct:.0f}",
        )

    # --- distribution sanity ---------------------------------------------
    for t in (a, b):
        vol = rets[t].std() * np.sqrt(252)
        au.record(
            f"{t} annualised vol is plausible", 0.15 < vol < 1.0,
            f"{vol:.1%} over the full sample",
        )

    corr = rets[a].corr(rets[b])
    au.record(
        "legs are related but not identical", 0.1 < corr < 0.95,
        f"full-sample daily return correlation {corr:.3f}",
    )

    return au


def cross_check_against_shared_cache(px: pd.DataFrame) -> str:
    """Compare the pair checkpoint against the separately downloaded cache.

    Parameters
    ----------
    px
        The pair checkpoint frame.

    Returns
    -------
    str
        A one-line summary of the comparison.

    Notes
    -----
    The 597-ticker cache was downloaded on a different day, in a different
    request, with a different code path. It is the same ultimate source, so
    agreement does not prove the prices are *right* -- but disagreement would
    prove one of the two is wrong, and that is worth knowing before building
    anything on top.
    """
    shared_path = RAW_DIR / "1d_close.pkl"
    if not shared_path.exists():
        return "shared cache absent, cross-check skipped"

    shared = pd.read_pickle(shared_path)
    cols = [c for c in px.columns if c in shared.columns]
    if not cols:
        return "neither leg present in the shared cache"

    idx = px.index.intersection(shared.index)
    diffs = []
    for t in cols:
        rel = ((px.loc[idx, t] - shared.loc[idx, t]).abs() / px.loc[idx, t]).dropna()
        diffs.append(f"{t} max {rel.max():.3%}, median {rel.median():.4%}")
    return f"{len(idx)} overlapping days; relative difference " + "; ".join(diffs)


def main() -> None:
    """Run the audit and write the report."""
    a, b = PAIR
    px = pd.read_pickle(RAW_DIR / f"pair_{a}_{b}.pkl")
    raw = pd.read_pickle(RAW_DIR / f"pair_{a}_{b}_raw.pkl")

    logger.info(
        "auditing %s/%s: %d rows, %s to %s (full sample, including the "
        "out-of-sample period; mechanical checks only)",
        a, b, len(px), px.index[0].date(), px.index[-1].date(),
    )

    au = audit(px, raw)

    cross = cross_check_against_shared_cache(px)
    au.record("agrees with the independently downloaded cache", "max 0.0" in cross
              or "0.000%" in cross, cross)

    # The ten largest moves on each leg, listed so they can be matched against
    # real events rather than assumed to be data errors.
    rets = px.pct_change().dropna()
    logger.info("largest daily moves, for eyeballing against real events:")
    for t in (a, b):
        top = rets[t].abs().nlargest(8)
        for d in top.index:
            tag = "IS " if d.date() < SPLIT_DATE else "OOS"
            logger.info(
                "  %s %s %-5s %+7.1f%%   (other leg %+6.1f%%)",
                tag, d.date(), t, 100 * rets[t][d], 100 * rets[b if t == a else a][d],
            )

    table = au.table()
    n_look = int((table["result"] == "LOOK").sum())
    logger.info("%d checks run, %d flagged for inspection", len(table), n_look)

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    out = TABLE_DIR / "data_quality.md"
    out.write_text(
        f"# Data quality audit: {a} / {b}\n\n"
        f"{len(px)} daily observations, {px.index[0].date()} to {px.index[-1].date()}.\n"
        f"Mechanical integrity checks only; no performance statistic was computed "
        f"on the out-of-sample period.\n\n"
        + table.to_markdown(index=False)
        + "\n",
        encoding="utf-8",
    )
    logger.info("report -> %s", out)

    registry.log_event(
        "data_quality_scan",
        f"full sample {px.index[0].date()}..{px.index[-1].date()}, "
        f"{len(table)} mechanical checks, {n_look} flagged. "
        "No spread, signal or performance statistic computed.",
    )

    assert not px.isna().any().any(), "NaNs present after the audit"
    assert (px > 0).all().all(), "non-positive prices present after the audit"
    assert not px.index.has_duplicates, "duplicate dates present after the audit"


if __name__ == "__main__":
    setup_logging()
    main()
