"""Extension: replace the single split with a rolling walk-forward.

Run::

    python scripts/ext_walkforward.py

Produces ``outputs/figures/ext_walkforward.*`` and
``outputs/tables/ext_walkforward.{csv,md}``.

Notes
-----
Optional extension from section 6 of the brief, chosen because it tests a
claim the core study already made on weaker evidence: that the signal was dead
by 1990, inside the training period, and that a single in-sample /
out-of-sample split could not reveal it.

Design declared in the ``PREREGISTRATION.md`` amendment of 14:25, before
running: rolling 10-year training window, 1-year test, stepping a year at a
time, beta re-fitted on each training fold and the same eighteen-configuration
selection rule applied honestly at each point in time. No observation in the
stitched curve was ever used to choose the parameters that traded it.

This adds no selection trials to the main study. The Deflated Sharpe continues
to discount the eighteen in-sample trials; these runs are tagged ``WF``.
"""
from __future__ import annotations

import itertools
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, registry, spread  # noqa: E402
from bsq.config import TABLE_DIR, TRADING_DAYS, setup_logging  # noqa: E402
from bsq.metrics import max_drawdown, sharpe  # noqa: E402
from bsq.spread import SpreadError  # noqa: E402

logger = logging.getLogger(__name__)

TRAIN_DAYS = 10 * TRADING_DAYS
TEST_DAYS = TRADING_DAYS
STEP_DAYS = TRADING_DAYS
COST_BPS = 5.0

GRID = list(itertools.product((1.5, 2.0, 2.5), (0.0, 0.5), (60, 120, 250)))

#: Trailing window for the stop rule, in years.
STOP_LOOKBACK_YEARS = 5


def walk_forward(px: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Run the rolling walk-forward over the whole history.

    Parameters
    ----------
    px
        Full two-column price history.

    Returns
    -------
    tuple of pd.DataFrame and pd.Series
        Per-fold summary, and the stitched test-period return series.

    Notes
    -----
    Each fold selects on its training window only and is measured on the year
    that follows. The test slice is run through ``run_config_on_slice`` with
    the training window attached, so the z-score is warmed up and a position
    open on the last training day carries into the test year, exactly as it
    would for someone running this live.
    """
    folds, pieces = [], []
    start = 0
    while start + TRAIN_DAYS + TEST_DAYS <= len(px):
        train = px.iloc[start : start + TRAIN_DAYS]
        combined = px.iloc[start : start + TRAIN_DAYS + TEST_DAYS]
        test_start = combined.index[TRAIN_DAYS].date()

        try:
            hr = spread.fit_hedge_ratio(train, log_prices=True)
        except SpreadError as exc:
            logger.warning(
                "fold starting %s: no usable hedge ratio (%s); sitting out",
                train.index[0].date(), exc,
            )
            start += STEP_DAYS
            continue

        best, best_sharpe = None, -np.inf
        for entry, exit_, window in GRID:
            cfg = spread.run_config(train, hr, entry, exit_, window, COST_BPS)
            sr = float(cfg.result.summary()["Sharpe"])
            if sr > best_sharpe:
                best, best_sharpe = (entry, exit_, window), sr

        entry, exit_, window = best
        test = spread.run_config_on_slice(
            combined, hr, entry, exit_, window, start=test_start, cost_bps=COST_BPS
        )
        test_ret = test.result.returns
        test_sharpe = float(sharpe(test_ret))

        folds.append({
            "train_from": train.index[0].date(),
            "train_to": train.index[-1].date(),
            "test_from": test_ret.index[0].date(),
            "test_to": test_ret.index[-1].date(),
            "beta": hr.beta,
            "entry": entry,
            "exit": exit_,
            "window": window,
            "train_sharpe": best_sharpe,
            "test_sharpe": test_sharpe,
            "test_return": float((1 + test_ret).prod() - 1),
            "n_trades": test.n_trades,
        })
        pieces.append(test_ret)
        start += STEP_DAYS

    stitched = pd.concat(pieces).sort_index()
    stitched = stitched[~stitched.index.duplicated(keep="first")]
    return pd.DataFrame(folds), stitched


def stop_year(stitched: pd.Series, years: int = STOP_LOOKBACK_YEARS) -> int | None:
    """First year whose trailing Sharpe turns negative and never recovers.

    Parameters
    ----------
    stitched
        The walk-forward return series.
    years
        Trailing window for the rolling Sharpe.

    Returns
    -------
    int or None
        The year, or ``None`` if the trailing Sharpe ends positive.

    Notes
    -----
    The rule was fixed before running. "Never recovers" is evaluated over the
    remainder of the sample, so this is a hindsight statement about when a
    practitioner *could* have stopped without later regret, not a claim that
    they would have known at the time.
    """
    window = years * TRADING_DAYS
    if len(stitched) <= window:
        return None
    rolling = stitched.rolling(window).apply(lambda r: sharpe(pd.Series(r)), raw=False)
    rolling = rolling.dropna()
    negative = rolling < 0
    for ts in rolling.index:
        if negative.loc[ts:].all():
            return int(ts.year)
    return None


def build_figure(folds: pd.DataFrame, stitched: pd.Series, stop: int | None) -> go.Figure:
    """Build the walk-forward exhibit.

    Parameters
    ----------
    folds
        Per-fold summary.
    stitched
        The stitched walk-forward return series.
    stop
        The stop year, if any.

    Returns
    -------
    go.Figure
        The stitched equity curve, then training versus test Sharpe per fold.
    """
    eq = (1 + stitched).cumprod()

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
        row_heights=[0.55, 0.45],
        subplot_titles=(
            "Stitched walk-forward equity. No day here was used to choose the "
            "parameters that traded it",
            "Per fold: Sharpe on the 10-year training window, and on the year that "
            "followed",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=eq.index, y=eq, name="walk-forward", mode="lines", showlegend=False,
            line={"color": fx.CRITICAL, "width": 2},
            hovertemplate="%{y:.2f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_hline(y=1.0, row=1, col=1, line={"color": fx.BASELINE, "width": 1})
    if stop:
        fig.add_vline(
            x=pd.Timestamp(f"{stop}-01-01"), row=1, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dash"},
            annotation_text=f"trailing {STOP_LOOKBACK_YEARS}y Sharpe turns negative "
                            f"for good: {stop}",
            annotation_position="top right",
            annotation_font={"color": fx.MUTED, "size": 11},
        )

    mid = pd.to_datetime(folds["test_from"])
    for col, colour, name in (
        ("train_sharpe", fx.INK_2, "training window (10y)"),
        ("test_sharpe", fx.CRITICAL, "the year after"),
    ):
        fig.add_trace(
            go.Scatter(
                x=mid, y=folds[col], name=name, mode="lines+markers",
                line={"color": colour, "width": 2}, marker={"size": 6},
                hovertemplate=f"{name}: %{{y:+.2f}}<extra></extra>",
            ),
            row=2, col=1,
        )
    fig.add_hline(y=0.0, row=2, col=1, line={"color": fx.BASELINE, "width": 1})

    rho = folds["train_sharpe"].corr(folds["test_sharpe"])
    fx.style(
        fig,
        "What a walk-forward would have told you, and when",
        f"Rolling 10-year training window, 1-year test, {len(folds)} folds, beta and "
        f"configuration re-chosen at every step.<br>Correlation between a fold's "
        f"training Sharpe and the Sharpe it then delivered: <b>{rho:+.3f}</b>.",
        height=780,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 150, "b": 56})
    # The stop-year annotation pushes the default x range years past the data.
    fig.update_xaxes(
        range=[eq.index[0] - pd.DateOffset(months=6),
               eq.index[-1] + pd.DateOffset(months=6)],
    )
    fig.update_yaxes(title_text="equity", row=1, col=1)
    fig.update_yaxes(title_text="net Sharpe", row=2, col=1)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Run the walk-forward and compare it against the single-split result."""
    px = pairs.load_pair()
    logger.info(
        "walk-forward over %s to %s: %d-day train, %d-day test, %d-day step",
        px.index[0].date(), px.index[-1].date(), TRAIN_DAYS, TEST_DAYS, STEP_DAYS,
    )

    folds, stitched = walk_forward(px)
    logger.info("%d folds, %d stitched test days", len(folds), len(stitched))

    wf_sharpe = float(sharpe(stitched))
    wf_total = float((1 + stitched).prod() - 1)
    wf_dd = float(max_drawdown(stitched))
    rho = float(folds["train_sharpe"].corr(folds["test_sharpe"]))
    stop = stop_year(stitched)

    logger.info("=== the three declared numbers ===")
    logger.info(
        "(1) stitched walk-forward Sharpe %+.4f, total return %+.1f%%, max DD %.1f%% "
        "- against %+.4f from the single in-sample split",
        wf_sharpe, 100 * wf_total, 100 * wf_dd, 0.1402,
    )
    logger.info(
        "(2) correlation between a fold's training Sharpe and the Sharpe it then "
        "delivered: %+.3f across %d folds", rho, len(folds),
    )
    logger.info(
        "    -> choosing the best of 18 on ten years of data %s predict the next year",
        "did not" if abs(rho) < 0.2 else "somewhat did",
    )
    logger.info(
        "(3) the trailing %d-year Sharpe turns negative for good in %s",
        STOP_LOOKBACK_YEARS, stop if stop else "never - it ends positive",
    )

    pos = int((folds["test_sharpe"] > 0).sum())
    logger.info("--- fold detail ---")
    logger.info(
        "test Sharpe positive in %d of %d folds (%.0f%%)",
        pos, len(folds), 100 * pos / len(folds),
    )
    logger.info(
        "mean training Sharpe %+.3f, mean test Sharpe %+.3f, decay %+.3f",
        folds["train_sharpe"].mean(), folds["test_sharpe"].mean(),
        folds["test_sharpe"].mean() - folds["train_sharpe"].mean(),
    )
    picks = folds.groupby(["entry", "exit", "window"]).size().sort_values(ascending=False)
    logger.info("configurations the selection rule picked, by frequency:\n%s", picks.to_string())
    logger.info(
        "beta re-fitted per fold ranged %.3f to %.3f (static study value 0.694)",
        folds["beta"].min(), folds["beta"].max(),
    )

    logger.info(
        "prediction written at 14:25 (stitched Sharpe <= 0, fold correlation near "
        "zero, stop year in the early 1990s): stitched %+.3f, correlation %+.3f, "
        "stop %s", wf_sharpe, rho, stop,
    )

    registry.log_event(
        "walkforward_extension",
        f"{len(folds)} folds, rolling {TRAIN_DAYS}d train / {TEST_DAYS}d test, beta "
        f"and config re-chosen per fold. Stitched Sharpe {wf_sharpe:+.4f}, "
        f"train/test fold correlation {rho:+.3f}, stop year {stop}. Extension, not "
        f"a selection trial.",
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    folds.to_csv(TABLE_DIR / "ext_walkforward_folds.csv", index=False)
    (TABLE_DIR / "ext_walkforward.md").write_text(
        "# Extension: rolling walk-forward\n\n"
        f"Rolling {TRAIN_DAYS // TRADING_DAYS}-year training window, "
        f"{TEST_DAYS // TRADING_DAYS}-year test, {len(folds)} folds across "
        f"{px.index[0].date()} to {px.index[-1].date()}. Beta and configuration "
        f"re-chosen on each training fold by the same rule as the main study. No day "
        f"in the stitched curve was used to choose the parameters that traded it.\n\n"
        f"| | |\n|---|---|\n"
        f"| Stitched walk-forward Sharpe | **{wf_sharpe:+.4f}** |\n"
        f"| Single-split in-sample Sharpe | +0.1402 |\n"
        f"| Total return | {100 * wf_total:+.1f}% |\n"
        f"| Max drawdown | {100 * wf_dd:.1f}% |\n"
        f"| Folds with positive test Sharpe | {pos} of {len(folds)} |\n"
        f"| Mean training Sharpe | {folds['train_sharpe'].mean():+.3f} |\n"
        f"| Mean test Sharpe | {folds['test_sharpe'].mean():+.3f} |\n"
        f"| **Train/test fold correlation** | **{rho:+.3f}** |\n"
        f"| Trailing {STOP_LOOKBACK_YEARS}y Sharpe turns negative for good | "
        f"**{stop}** |\n"
        f"| Re-fitted beta range | {folds['beta'].min():.3f} to "
        f"{folds['beta'].max():.3f} |\n\n"
        "## Folds\n\n"
        + folds.round(4).to_markdown(index=False)
        + "\n",
        encoding="utf-8",
    )

    fx.save(build_figure(folds, stitched, stop), "ext_walkforward")
    logger.info("walk-forward extension complete")


if __name__ == "__main__":
    setup_logging()
    main()
