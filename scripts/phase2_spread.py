"""Phase 2a: estimate the hedge ratio and test whether the spread is tradeable.

Run::

    python scripts/phase2_spread.py

Produces ``outputs/figures/phase2_spread.*`` and
``outputs/tables/phase2_spread_diagnostics.{csv,md}``.

Notes
-----
No backtest and no parameter runs here, so nothing in this script counts
against the declared trial budget. This stage answers one question -- is there
a combination of these two legs that mean-reverts at all? -- and the answer
decides whether the eighteen configurations in the pre-registration are worth
running.

The hedge ratio is fitted on the in-sample period only and carries its
estimation window on the returned object, so applying it to out-of-sample data
later is explicit rather than accidental.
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
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402

logger = logging.getLogger(__name__)

#: Windows the diagnostics are reported for. These are the three pre-registered
#: z-score lookbacks; reporting the spread's behaviour at each is description,
#: not selection, and no performance number is computed here.
WINDOWS = (60, 120, 250)

#: Length of the sub-periods the stationarity test is repeated on, so a single
#: full-sample p-value cannot hide a relationship that only worked in one era.
SUBPERIOD_YEARS = 7


def subperiod_diagnostics(
    px: pd.DataFrame,
    hr: spread.HedgeRatio,
    years: int = SUBPERIOD_YEARS,
) -> pd.DataFrame:
    """Re-test the spread on consecutive sub-periods of the in-sample window.

    Parameters
    ----------
    px
        In-sample price frame.
    hr
        Hedge ratio fitted on the whole in-sample window.
    years
        Length of each sub-period.

    Returns
    -------
    pd.DataFrame
        One row per sub-period: ADF statistic and p-value, half-life, mean
        crossings, and the spread's mean and standard deviation.

    Notes
    -----
    The hedge ratio is held fixed at the full in-sample estimate rather than
    refitted per sub-period. The question here is whether *the* spread -- the
    one the strategy would actually trade -- behaves consistently over time,
    not whether some spread can be fitted to each era separately. Refitting
    would answer the easier question and flatter the result.
    """
    s = spread.build_spread(px, hr)
    rows = []
    start = s.index[0]
    while start < s.index[-1]:
        end = start + pd.DateOffset(years=years)
        chunk = s.loc[start:end]
        if len(chunk) < 250:
            break
        adf = spread.adf_test(chunk)
        rows.append({
            "from": chunk.index[0].date(),
            "to": chunk.index[-1].date(),
            "n": len(chunk),
            "adf_stat": adf["stat"],
            "adf_p": adf["pvalue"],
            "half_life_d": spread.half_life(chunk),
            "crossings": spread.mean_crossings(chunk),
            "spread_mean": float(chunk.mean()),
            "spread_sd": float(chunk.std()),
        })
        start = end
    return pd.DataFrame(rows)


def build_figure(px: pd.DataFrame, hr: spread.HedgeRatio, window: int) -> go.Figure:
    """Build the Phase 2 spread exhibit.

    Parameters
    ----------
    px
        In-sample price frame.
    hr
        The fitted hedge ratio.
    window
        Z-score lookback to display.

    Returns
    -------
    go.Figure
        Two stacked panels: the spread against its rolling mean, and the
        z-score with the pre-registered entry thresholds marked.
    """
    s = spread.build_spread(px, hr)
    z = spread.zscore(s, window)
    mu = s.shift(1).rolling(window).mean()

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.10,
        row_heights=[0.55, 0.45],
        subplot_titles=(
            f"Spread  log({hr.dependent}) - {hr.beta:.3f} x log({hr.independent}), "
            f"against its {window}-day rolling mean",
            f"Z-score of the spread, {window}-day window",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=s.index, y=s, name="spread", mode="lines",
            line={"color": fx.INK_2, "width": 2},
            hovertemplate="spread %{y:.3f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=mu.index, y=mu, name=f"{window}d mean", mode="lines",
            line={"color": fx.LEG_COLOUR["AMD"], "width": 2, "dash": "dot"},
            hovertemplate="mean %{y:.3f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_hline(
        y=float(s.mean()), row=1, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dash"},
        annotation_text=f"full-sample mean {s.mean():.2f}",
        annotation_font={"color": fx.MUTED, "size": 11},
        annotation_position="bottom right",
    )

    fig.add_trace(
        go.Scatter(
            x=z.index, y=z, name="z-score", mode="lines", showlegend=False,
            line={"color": fx.LEG_COLOUR["INTC"], "width": 2},
            hovertemplate="z %{y:+.2f}<extra></extra>",
        ),
        row=2, col=1,
    )
    for level in (-2.5, -2.0, -1.5, 1.5, 2.0, 2.5):
        fig.add_hline(
            y=level, row=2, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        )
    fig.add_hline(y=0.0, row=2, col=1, line={"color": fx.BASELINE, "width": 1})
    fig.add_annotation(
        x=z.index[-1], y=2.5, row=2, col=1, text="entry band 1.5 / 2.0 / 2.5",
        showarrow=False, xanchor="right", yshift=10,
        font={"color": fx.MUTED, "size": 11},
    )

    fx.style(
        fig,
        "The spread the strategy would actually trade",
        f"Hedge ratio fitted on in-sample data only: beta {hr.beta:.3f}, "
        f"R-squared {hr.r_squared:.3f}, {hr.fit_start} to {hr.fit_end}.",
        height=760,
    )
    fig.update_layout(margin={"l": 72, "r": 108, "t": 128, "b": 56})
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Fit the hedge ratio, test the spread, and report what it is worth."""
    px = pairs.in_sample(pairs.load_pair())
    a, b = px.columns[:2]

    hr = spread.fit_hedge_ratio(px, log_prices=True)
    logger.info("hedge ratio: %s", hr)
    assert hr.fit_end.isoformat() == "2014-12-31", "hedge ratio fitted past the split"

    s = spread.build_spread(px, hr)
    adf = spread.adf_test(s)
    hl = spread.half_life(s)
    cross = spread.mean_crossings(s)

    logger.info("--- spread diagnostics, full in-sample window ---")
    logger.info(
        "ADF: stat %.3f, p %.4f  (5%% critical %.2f, 1%% critical %.2f)",
        adf["stat"], adf["pvalue"], adf["crit_5pct"], adf["crit_1pct"],
    )
    logger.info(
        "half-life: %s trading days",
        f"{hl:.1f}" if np.isfinite(hl) else "infinite (no mean reversion)",
    )
    logger.info("mean crossings: %d in %d days", cross, len(s))
    logger.info("spread mean %.4f, sd %.4f, range %.3f to %.3f",
                s.mean(), s.std(), s.min(), s.max())

    verdict = (
        "reject the unit root" if adf["pvalue"] < 0.05
        else "CANNOT reject a unit root"
    )
    logger.info("-> at 5%%: %s", verdict)
    logger.info(
        "   (ADF critical values are optimistic here: beta was chosen on this "
        "same data to make the spread look as stationary as possible)"
    )

    # Compare against the naive beta=1 spread from Phase 1, so the regression
    # has to earn its place rather than being assumed to help.
    naive = np.log(px[a]) - np.log(px[b])
    naive_adf = spread.adf_test(naive)
    logger.info(
        "for contrast, the naive beta=1 spread: ADF p %.4f, half-life %s, %d crossings",
        naive_adf["pvalue"],
        f"{spread.half_life(naive):.0f}" if np.isfinite(spread.half_life(naive)) else "inf",
        spread.mean_crossings(naive),
    )

    sub = subperiod_diagnostics(px, hr)
    logger.info("--- same spread, %d-year sub-periods ---", SUBPERIOD_YEARS)
    logger.info("\n%s", sub.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    stationary = int((sub["adf_p"] < 0.05).sum())
    logger.info(
        "%d of %d sub-periods reject a unit root at 5%%", stationary, len(sub)
    )

    rows = []
    for w in WINDOWS:
        z = spread.zscore(s, w)
        rows.append({
            "window": w,
            "z_sd": float(z.std()),
            "pct_beyond_1.5": float((z.abs() > 1.5).mean()),
            "pct_beyond_2.0": float((z.abs() > 2.0).mean()),
            "pct_beyond_2.5": float((z.abs() > 2.5).mean()),
        })
    zstats = pd.DataFrame(rows).set_index("window")
    logger.info("--- how often each entry band is reached ---")
    logger.info("\n%s", zstats.to_string(float_format=lambda v: f"{v:.3f}"))

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    summary = pd.DataFrame([{
        "beta": hr.beta, "alpha": hr.alpha, "r_squared": hr.r_squared,
        "adf_stat": adf["stat"], "adf_p": adf["pvalue"],
        "half_life_days": hl, "mean_crossings": cross,
        "naive_adf_p": naive_adf["pvalue"],
        "subperiods_stationary": stationary, "subperiods_total": len(sub),
    }])
    summary.to_csv(TABLE_DIR / "phase2_spread_diagnostics.csv", index=False)
    (TABLE_DIR / "phase2_spread_diagnostics.md").write_text(
        "# Phase 2a: spread diagnostics (in-sample)\n\n"
        + summary.T.rename(columns={0: "value"}).to_markdown()
        + "\n\n## Sub-periods\n\n"
        + sub.to_markdown(index=False)
        + "\n\n## Z-score band frequency\n\n"
        + zstats.to_markdown()
        + "\n",
        encoding="utf-8",
    )

    fig = build_figure(px, hr, window=120)
    fx.save(fig, "phase2_spread")
    logger.info("phase 2a complete")


if __name__ == "__main__":
    setup_logging()
    main()
