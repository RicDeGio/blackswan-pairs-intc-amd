"""Phase 3: is the relationship stable, and does the signal care?

Run::

    python scripts/phase3_stability.py

Produces ``outputs/figures/phase3_stability.*`` and
``outputs/tables/phase3_regimes.{csv,md}``.

Notes
-----
Menu choice: the **medium** option -- rolling hedge ratio plus a rolling
stationarity test -- rather than the simple rolling-correlation option. Return
correlation can stay high while the *level* relationship breaks, which is the
exact failure mode Phase 2 found, so the simple option would have missed it.

The regime rule was fixed in the ``PREREGISTRATION.md`` amendment of 10:25,
before these statistics were computed: weak = top tercile of the rolling ADF
p-value, strong = bottom tercile, 500-day window re-estimated every 10 days.

In-sample only. No trials are added: the frozen configuration is re-run on
subsets of a period it has already been run on.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, spread  # noqa: E402
from bsq.config import TABLE_DIR, TRADING_DAYS, setup_logging  # noqa: E402
from bsq.metrics import sharpe  # noqa: E402

logger = logging.getLogger(__name__)

ROLL_WINDOW = 500
ROLL_STEP = 10

# The configuration frozen at the end of Phase 2b. Hardcoded rather than
# re-selected, so this script cannot quietly pick a different one.
FROZEN = {"entry": 1.5, "exit_": 0.5, "window": 60}


def classify_regimes(adf: pd.DataFrame) -> pd.Series:
    """Label each rolling window strong, middle or weak.

    Parameters
    ----------
    adf
        Output of :func:`bsq.spread.rolling_adf`.

    Returns
    -------
    pd.Series
        One of ``"strong"``, ``"middle"``, ``"weak"`` per row.

    Notes
    -----
    Terciles of the in-sample rolling ADF p-value distribution, as declared.
    A lower p-value is stronger evidence against a unit root, so the bottom
    tercile is the strong regime.
    """
    q1, q2 = adf["adf_p"].quantile([1 / 3, 2 / 3])
    labels = pd.Series("middle", index=adf.index, name="regime")
    labels[adf["adf_p"] <= q1] = "strong"
    labels[adf["adf_p"] > q2] = "weak"
    return labels


def daily_regime(labels: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Expand step-sampled regime labels onto every trading day.

    Parameters
    ----------
    labels
        Regime per rolling-window end date.
    index
        The daily index to expand onto.

    Returns
    -------
    pd.Series
        Regime label per day, carried forward from the most recent window.

    Notes
    -----
    Forward fill, never backward: a day's label comes from a window that
    ended on or before that day, so the classification uses no future data.
    """
    return labels.reindex(index, method="ffill")


def build_figure(
    beta: pd.DataFrame,
    adf: pd.DataFrame,
    labels: pd.Series,
    static_beta: float,
) -> go.Figure:
    """Build the Phase 3 stability exhibit.

    Parameters
    ----------
    beta
        Rolling hedge ratio estimates.
    adf
        Rolling ADF results.
    labels
        Regime labels aligned to ``adf``.
    static_beta
        The single in-sample hedge ratio Phase 2 actually trades.

    Returns
    -------
    go.Figure
        Three stacked panels: rolling beta against the static one, rolling
        R-squared, and the rolling ADF p-value with the weak-regime cutoff.
    """
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.09,
        row_heights=[0.38, 0.26, 0.36],
        subplot_titles=(
            f"Rolling hedge ratio, {ROLL_WINDOW}-day window, "
            f"against the single static beta Phase 2 trades",
            "Rolling R-squared of the same regression",
            "Rolling ADF p-value of the spread. Above the line, a unit root "
            "cannot be rejected even at 10%",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=beta.index, y=beta["beta"], name="rolling beta", mode="lines",
            line={"color": fx.LEG_COLOUR["INTC"], "width": 2},
            hovertemplate="beta %{y:.3f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_hline(
        y=static_beta, row=1, col=1,
        line={"color": fx.LEG_COLOUR["AMD"], "width": 2, "dash": "dash"},
        annotation_text=f"static beta {static_beta:.3f}",
        annotation_font={"color": fx.LEG_COLOUR["AMD"], "size": 11},
        annotation_position="top right",
    )
    fig.add_hline(y=0.0, row=1, col=1, line={"color": fx.BASELINE, "width": 1})

    fig.add_trace(
        go.Scatter(
            x=beta.index, y=beta["r_squared"], name="R-squared", mode="lines",
            showlegend=False, line={"color": fx.INK_2, "width": 2},
            hovertemplate="R2 %{y:.3f}<extra></extra>",
        ),
        row=2, col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=adf.index, y=adf["adf_p"], name="ADF p-value", mode="lines",
            showlegend=False, line={"color": fx.INK_2, "width": 2},
            hovertemplate="ADF p %{y:.3f}<extra></extra>",
        ),
        row=3, col=1,
    )
    for level, colour, label, where in (
        (0.05, fx.GOOD, "5%: spread is stationary below here", "top right"),
        (0.10, fx.WARNING, "10%", "top left"),
    ):
        fig.add_hline(
            y=level, row=3, col=1,
            line={"color": colour, "width": 1, "dash": "dot"},
            annotation_text=label, annotation_position=where,
            annotation_font={"color": colour, "size": 11},
        )

    weak = labels[labels == "weak"]
    for d in weak.index:
        fig.add_vrect(
            x0=d - pd.Timedelta("5D"), x1=d + pd.Timedelta("5D"),
            row=3, col=1, fillcolor=fx.CRITICAL, opacity=0.10,
            line_width=0, layer="below",
        )
    fig.add_annotation(
        x=adf.index[-1], y=1.0, row=3, col=1, text="shaded: weak regime (top tercile)",
        showarrow=False, xanchor="right", yshift=-6,
        font={"color": fx.CRITICAL, "size": 11},
    )

    fx.style(
        fig,
        "The relationship never settled",
        f"In-sample, {ROLL_WINDOW}-day rolling windows re-estimated every "
        f"{ROLL_STEP} days. Regime terciles declared before computing them.",
        height=900,
    )
    fig.update_layout(margin={"l": 72, "r": 108, "t": 128, "b": 56})
    fig.update_yaxes(range=[0, 1.02], row=2, col=1)
    fig.update_yaxes(range=[0, 1.02], row=3, col=1)
    for ann in fig.layout.annotations[:3]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Measure stability, then ask whether the frozen signal notices."""
    px = pairs.in_sample(pairs.load_pair())
    hr = spread.fit_hedge_ratio(px, log_prices=True)
    logger.info("hedge ratio: %s", hr)
    s = spread.build_spread(px, hr)

    logger.info("rolling hedge ratio, %d-day window every %d days...", ROLL_WINDOW, ROLL_STEP)
    beta = spread.rolling_hedge_ratio(px, window=ROLL_WINDOW, step=ROLL_STEP)
    logger.info("rolling ADF, same grid...")
    adf = spread.rolling_adf(s, window=ROLL_WINDOW, step=ROLL_STEP)

    assert len(beta) == len(adf), "rolling grids are misaligned"
    assert beta.index.equals(adf.index), "rolling grids have different dates"

    # --- how unstable is the hedge ratio? --------------------------------
    logger.info("--- rolling hedge ratio ---")
    logger.info(
        "beta: min %.3f, median %.3f, max %.3f, sd %.3f  (static %.3f)",
        beta["beta"].min(), beta["beta"].median(), beta["beta"].max(),
        beta["beta"].std(), hr.beta,
    )
    neg = float((beta["beta"] < 0).mean())
    logger.info(
        "beta is negative in %.0f%% of windows - the legs move apart, not together",
        100 * neg,
    )
    logger.info(
        "rolling R-squared: median %.3f, above 0.5 in %.0f%% of windows",
        beta["r_squared"].median(), 100 * float((beta["r_squared"] > 0.5).mean()),
    )

    # --- how often is the spread stationary at all? ----------------------
    logger.info("--- rolling ADF ---")
    for level in (0.01, 0.05, 0.10):
        logger.info(
            "windows rejecting a unit root at %4.0f%%: %3d of %d (%.0f%%)",
            100 * level, int((adf["adf_p"] < level).sum()), len(adf),
            100 * float((adf["adf_p"] < level).mean()),
        )
    logger.info("ADF p-value: median %.3f, min %.3f", adf["adf_p"].median(), adf["adf_p"].min())

    labels = classify_regimes(adf)
    q1, q2 = adf["adf_p"].quantile([1 / 3, 2 / 3])
    logger.info(
        "regime terciles: strong p <= %.3f, weak p > %.3f", q1, q2,
    )
    logger.info("%s", labels.value_counts().to_string())

    # --- does the frozen signal perform worse in weak regimes? -----------
    cfg = spread.run_config(px, hr, cost_bps=5.0, **FROZEN)
    regime_daily = daily_regime(labels, cfg.result.returns.index)
    rets = cfg.result.returns

    rows = []
    for name in ("strong", "middle", "weak"):
        mask = regime_daily == name
        r = rets[mask]
        if r.empty:
            continue
        rows.append({
            "regime": name,
            "days": int(mask.sum()),
            "share": float(mask.mean()),
            "mean_daily_bps": float(1e4 * r.mean()),
            "ann_vol": float(r.std() * np.sqrt(TRADING_DAYS)),
            "sharpe": float(sharpe(r)),
            "total_return": float((1 + r).prod() - 1),
        })
    table = pd.DataFrame(rows).set_index("regime")

    logger.info("--- the frozen config (entry %.1f, exit %.1f, window %d) by regime ---",
                FROZEN["entry"], FROZEN["exit_"], FROZEN["window"])
    logger.info("\n%s", table.to_string(float_format=lambda v: f"{v:.3f}"))

    strong_sr = table.loc["strong", "sharpe"] if "strong" in table.index else np.nan
    weak_sr = table.loc["weak", "sharpe"] if "weak" in table.index else np.nan
    gap = strong_sr - weak_sr
    logger.info(
        "strong minus weak Sharpe: %+.3f  (strong %+.3f, weak %+.3f)",
        gap, strong_sr, weak_sr,
    )
    logger.info(
        "prediction written at 10:25 was that this gap would be small and not "
        "clearly signed: %s",
        "held" if abs(gap) < 0.25 else "did NOT hold",
    )

    # The prediction failed, so the finding gets attacked before it is believed.
    # Two ways a regime gap this large could be an artefact rather than an effect.

    # (1) Confounded with time: if "strong" windows all sit in one era and
    #     "weak" in another, the gap is a trend, not a regime.
    era = pd.crosstab((labels.index.year // 10) * 10, labels)
    era_share = (100 * era.div(era.sum(axis=1), axis=0)).round(0).astype(int)
    logger.info("--- is the regime split confounded with time? ---")
    logger.info("share of each decade's windows by regime (%%)\n%s", era_share.to_string())

    # (2) Driven by a handful of days: if trimming the tails kills the gap,
    #     it is a few prints rather than a property of the regime.
    logger.info("--- does the gap survive, decade by decade and trimmed? ---")
    per_era = []
    for dec, chunk in rets.groupby((rets.index.year // 10) * 10):
        g = regime_daily.loc[chunk.index]
        st, wk = chunk[g == "strong"], chunk[g == "weak"]
        if len(st) < 60 or len(wk) < 60:
            continue
        per_era.append({
            "decade": f"{dec}s", "strong": float(sharpe(st)), "weak": float(sharpe(wk)),
            "gap": float(sharpe(st) - sharpe(wk)), "n_strong": len(st), "n_weak": len(wk),
        })
    era_table = pd.DataFrame(per_era).set_index("decade")
    logger.info("\n%s", era_table.to_string(float_format=lambda v: f"{v:.3f}"))
    logger.info(
        "the gap is positive in %d of %d decades",
        int((era_table["gap"] > 0).sum()), len(era_table),
    )

    trimmed = {}
    for name in ("strong", "weak"):
        x = rets[regime_daily == name]
        keep = x[(x > x.quantile(0.01)) & (x < x.quantile(0.99))]
        trimmed[name] = float(sharpe(keep))
    logger.info(
        "with the top and bottom 1%% of days removed: strong %+.3f, weak %+.3f, "
        "gap %+.3f (untrimmed gap %+.3f)",
        trimmed["strong"], trimmed["weak"],
        trimmed["strong"] - trimmed["weak"], gap,
    )
    logger.info(
        "note: the median daily return is 0.00 bps in both regimes, which is an "
        "artefact of being flat %.0f%% of the time, not evidence of anything",
        100 * (1 - cfg.time_in_market),
    )
    logger.info(
        "--- what this is and is not ---"
    )
    logger.info(
        "It is an in-sample association, conditioned on a statistic computed "
        "in-sample. It is NOT a strategy: a regime-filtered version of this "
        "signal was not pre-registered, and building one now, after seeing "
        "this table, is exactly the move this exercise is about not making."
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLE_DIR / "phase3_regimes.csv")
    (TABLE_DIR / "phase3_regimes.md").write_text(
        "# Phase 3: stability and regime-conditional performance (in-sample)\n\n"
        f"Rolling window {ROLL_WINDOW} days, step {ROLL_STEP}. "
        f"Regimes are terciles of the rolling ADF p-value, declared in advance.\n\n"
        f"Rolling beta: min {beta['beta'].min():.3f}, median "
        f"{beta['beta'].median():.3f}, max {beta['beta'].max():.3f}, "
        f"negative in {100 * neg:.0f}% of windows. Static beta {hr.beta:.3f}.\n\n"
        f"Windows rejecting a unit root at 5%: "
        f"{int((adf['adf_p'] < 0.05).sum())} of {len(adf)}.\n\n"
        + table.round(4).to_markdown()
        + f"\n\nStrong minus weak Sharpe: {gap:+.3f}.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(beta, adf, labels, hr.beta), "phase3_stability")
    logger.info("phase 3 complete")


if __name__ == "__main__":
    setup_logging()
    main()
