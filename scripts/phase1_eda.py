"""Phase 1: load the pair, sanity-check it, and look at the relationship.

Run::

    python scripts/phase1_eda.py

Produces ``outputs/figures/phase1_overview.*`` and
``outputs/tables/phase1_correlation_by_decade.{csv,md}``.

Notes
-----
**This phase runs on in-sample data only.** The brief's Phase 1 invites a look
at how the relationship drifts "over the decades", which would mean plotting the
full history including the period reserved for out-of-sample testing. Looking at
it descriptively is not the same as tuning on it, but it is still looking, and
the cheapest way to keep the out-of-sample claim clean is to not look at all.
The full-sample versions of these exhibits are produced after the unlock, for
the writeup.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots
from statsmodels.tsa.stattools import adfuller

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402

logger = logging.getLogger(__name__)

CORR_WINDOW = 120


def build_overview(px: pd.DataFrame, corr_window: int = CORR_WINDOW) -> go.Figure:
    """Build the three-panel Phase 1 exhibit.

    Parameters
    ----------
    px
        Two-column price frame, in-sample.
    corr_window
        Lookback in trading days for the rolling return correlation.

    Returns
    -------
    go.Figure
        Stacked panels sharing a date axis: indexed prices on a log scale, the
        price ratio, and the rolling return correlation.

    Notes
    -----
    The two legs are indexed to 100 at the first date and drawn on a single log
    axis rather than on two y-axes: a dual axis would let the reader read any
    relationship they like into the crossing points, which is exactly the
    question this project is supposed to answer with a regression instead.
    """
    a, b = px.columns[:2]
    indexed = 100 * px / px.iloc[0]
    ratio = px[a] / px[b]
    corr = pairs.rolling_correlation(px, window=corr_window)
    mean_corr = corr.mean()

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.09,
        row_heights=[0.40, 0.30, 0.30],
        subplot_titles=(
            f"Both legs indexed to 100 at {px.index[0].date()}, log scale",
            f"Price ratio {a} / {b}, log scale",
            f"{corr_window}-day rolling correlation of daily returns",
        ),
    )

    for t in (a, b):
        fig.add_trace(
            go.Scatter(
                x=indexed.index, y=indexed[t], name=t, mode="lines",
                line={"color": fx.LEG_COLOUR[t], "width": 2},
                hovertemplate=f"{t} %{{y:,.0f}}<extra></extra>",
            ),
            row=1, col=1,
        )
        fx.end_label(
            fig, indexed.index[-1], float(indexed[t].iloc[-1]), t,
            fx.LEG_COLOUR[t], row=1, log_y=True,
        )

    fig.add_trace(
        go.Scatter(
            x=ratio.index, y=ratio, name="ratio", mode="lines", showlegend=False,
            line={"color": fx.INK_2, "width": 2},
            hovertemplate="ratio %{y:,.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_hline(
        y=float(ratio.median()), row=2, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        annotation_text=f"median {ratio.median():,.2f}",
        annotation_font={"color": fx.MUTED, "size": 11},
        annotation_position="bottom right",
    )

    fig.add_trace(
        go.Scatter(
            x=corr.index, y=corr, name="rolling corr", mode="lines", showlegend=False,
            line={"color": fx.LEG_COLOUR[a], "width": 2},
            hovertemplate="corr %{y:.2f}<extra></extra>",
        ),
        row=3, col=1,
    )
    fig.add_hline(
        y=float(mean_corr), row=3, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        annotation_text=f"mean {mean_corr:.2f}",
        annotation_font={"color": fx.MUTED, "size": 11},
        annotation_position="bottom right",
    )

    fx.style(
        fig,
        f"{a} and {b}: one relationship, forty years",
        f"In-sample only, {px.index[0].date()} to {px.index[-1].date()}. "
        "The out-of-sample period is withheld until the signal is frozen.",
        height=900,
    )
    fig.update_layout(margin={"l": 72, "r": 108, "t": 128, "b": 56})
    fig.update_yaxes(
        type="log", row=1, col=1,
        tickvals=[100, 1_000, 10_000], ticktext=["100", "1,000", "10,000"],
    )
    fig.update_yaxes(
        type="log", row=2, col=1,
        tickvals=[0.02, 0.1, 0.5, 1, 2, 10], ticktext=["0.02", "0.1", "0.5", "1", "2", "10"],
    )
    fig.update_yaxes(range=[-0.1, 1.0], dtick=0.25, row=3, col=1)
    for ann in fig.layout.annotations[:3]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Run Phase 1 end to end, asserting every number it reports."""
    px_all = pairs.load_pair()
    px = pairs.in_sample(px_all)
    a, b = px.columns[:2]

    assert len(px) == 8777, f"in-sample row count changed: {len(px)}"
    assert px.index[0].date().isoformat() == "1980-03-17"
    assert px.index[-1].date().isoformat() == "2014-12-31"
    assert not px.isna().any().any(), "NaNs in the in-sample frame"
    assert (px > 0).all().all(), "non-positive prices"

    rets = pairs.returns(px)
    corr_full = float(rets[a].corr(rets[b]))
    logger.info("full in-sample correlation of daily returns: %.3f", corr_full)
    assert 0.0 < corr_full < 1.0, f"implausible correlation {corr_full}"

    # A 1-for-2 split shows up as a one-day -50% return. Flag anything that
    # large so a data problem cannot be mistaken for a market move.
    extreme = rets[(rets.abs() > 0.40).any(axis=1)]
    logger.info("days with a move beyond +/-40%% on either leg: %d", len(extreme))
    for d, row in extreme.iterrows():
        logger.info("  %s  %s %+.1f%%  %s %+.1f%%", d.date(), a, 100 * row[a], b, 100 * row[b])

    corr = pairs.rolling_correlation(px, window=CORR_WINDOW)
    logger.info(
        "rolling corr: min %.2f (%s), max %.2f (%s), mean %.2f",
        corr.min(), corr.idxmin().date(), corr.max(), corr.idxmax().date(), corr.mean(),
    )

    by_decade = pairs.correlation_by_decade(px)
    assert by_decade["corr"].between(-1, 1).all(), "decade correlation out of range"
    assert int(by_decade["n_days"].sum()) == len(rets), "decade split lost rows"

    ratio = px[a] / px[b]
    logger.info(
        "price ratio %s/%s: min %.2f, median %.2f, max %.2f, last %.2f",
        a, b, ratio.min(), ratio.median(), ratio.max(), ratio.iloc[-1],
    )
    log_ratio = np.log(ratio)
    crossings = int((np.sign(log_ratio - log_ratio.mean()).diff() != 0).sum() - 1)
    logger.info(
        "log-ratio crosses its own full-sample mean %d times in %d days",
        crossings, len(log_ratio),
    )

    # The naive beta=1 spread. If this were already stationary there would be
    # no reason to estimate a hedge ratio at all, so testing it is how Phase 2
    # earns its regression rather than assuming it.
    stat, pvalue, _, nobs, crit, _ = adfuller(log_ratio, autolag="AIC", result_object=False)
    logger.info(
        "ADF on log(%s/%s), the beta=1 spread: stat %.2f, p %.3f, n %d, 5%% crit %.2f",
        a, b, stat, pvalue, nobs, crit["5%"],
    )
    logger.info(
        "  -> %s at 5%%: the naive ratio is %s",
        "reject unit root" if pvalue < 0.05 else "cannot reject a unit root",
        "mean-reverting" if pvalue < 0.05 else "not usable as a spread",
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    out = by_decade.copy()
    for c in out.columns:
        if c.endswith("_cagr"):
            out[c] = (100 * out[c]).round(1)
    out["corr"] = out["corr"].round(3)
    out.to_csv(TABLE_DIR / "phase1_correlation_by_decade.csv")
    (TABLE_DIR / "phase1_correlation_by_decade.md").write_text(
        out.to_markdown(), encoding="utf-8"
    )
    logger.info("\n%s", out.to_string())

    fig = build_overview(px)
    fx.save(fig, "phase1_overview")
    logger.info("phase 1 complete")


if __name__ == "__main__":
    setup_logging()
    main()
