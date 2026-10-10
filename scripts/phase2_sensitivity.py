"""How much does the result depend on landing exactly on the chosen parameters?

Run::

    python scripts/phase2_sensitivity.py

Produces ``outputs/figures/phase2_sensitivity_fine.*``,
``outputs/figures/phase2_exit_slice.*`` and
``outputs/tables/phase2_sensitivity.{csv,md}``.

Notes
-----
Answers the brief's third validation bullet directly: *"check how sensitive
your result is to small changes in the parameters... if a tiny change
collapses the result, that is a sign you found noise, not a real effect; say
so."* The declared eighteen-point grid moves entry in steps of 0.5 and jumps
the window 60 to 120 to 250, which is not small.

**These runs cannot influence the result.** The configuration was frozen at
10:17:50 and run out-of-sample at 11:13:12, both timestamped in the registry.
This scan happens afterwards and revises nothing. It is logged under
``IS_sens`` and ``OOS_sens`` so a reader can separate it from the eighteen
trials that drove the selection; the Deflated Sharpe still discounts 18.

The sharpest number here is the correlation between the two surfaces. If the
parameter landscape carried information, settings that worked in-sample would
tend to work out-of-sample. If that correlation is near zero, the in-sample
surface was noise and no amount of care in picking a point on it would have
helped.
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
from bsq import pairs, registry, spread  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402

logger = logging.getLogger(__name__)

ENTRIES = np.round(np.arange(1.0, 3.01, 0.1), 2)
WINDOWS = np.arange(20, 301, 10)
EXITS = np.round(np.arange(0.0, 1.41, 0.1), 2)

FROZEN_ENTRY = 1.5
FROZEN_EXIT = 0.5
FROZEN_WINDOW = 60
COST_BPS = 5.0


def scan(
    px: pd.DataFrame,
    hr: spread.HedgeRatio,
    sample: str,
    start: object = None,
) -> pd.DataFrame:
    """Evaluate the fine entry-by-window grid on one period.

    Parameters
    ----------
    px
        Price frame. For the out-of-sample scan this is the full history, so
        the z-score has its warm-up.
    hr
        The in-sample hedge ratio, unchanged.
    sample
        Registry tag, ``"IS_sens"`` or ``"OOS_sens"``.
    start
        First date to measure, for the out-of-sample scan. ``None`` measures
        the whole frame.

    Returns
    -------
    pd.DataFrame
        Rows indexed by window, columns by entry, values net Sharpe.
    """
    out = pd.DataFrame(index=WINDOWS, columns=ENTRIES, dtype=float)
    for w in WINDOWS:
        for e in ENTRIES:
            if start is None:
                cfg = spread.run_config(px, hr, float(e), FROZEN_EXIT, int(w), COST_BPS)
            else:
                cfg = spread.run_config_on_slice(
                    px, hr, float(e), FROZEN_EXIT, int(w), start=start, cost_bps=COST_BPS
                )
            out.loc[w, e] = float(cfg.result.summary()["Sharpe"])
        logger.debug("%s window %d done", sample, w)
    logger.info("%s: %d cells evaluated", sample, out.size)
    return out


def steps_to_halve(surface: pd.DataFrame, entry: float, window: int) -> int | None:
    """Chebyshev distance in grid steps to the nearest cell at half the value.

    Parameters
    ----------
    surface
        Net Sharpe indexed by window, columns by entry.
    entry, window
        The frozen configuration's coordinates.

    Returns
    -------
    int or None
        Smallest ring radius containing a cell whose Sharpe is at or below
        half the centre's, or ``None`` if none exists in the grid.

    Notes
    -----
    Grid steps rather than parameter units, because entry and window are in
    different units and the question is "how small a change", not "how small a
    number". One step is 0.1 of entry or 10 days of window.
    """
    rows = list(surface.index)
    cols = list(surface.columns)
    ri, ci = rows.index(window), cols.index(entry)
    centre = surface.iloc[ri, ci]
    target = centre / 2.0

    for radius in range(1, max(len(rows), len(cols))):
        for r in range(max(0, ri - radius), min(len(rows), ri + radius + 1)):
            for c in range(max(0, ci - radius), min(len(cols), ci + radius + 1)):
                if max(abs(r - ri), abs(c - ci)) != radius:
                    continue
                if surface.iloc[r, c] <= target:
                    return radius
    return None


def build_surface_figure(is_s: pd.DataFrame, oos_s: pd.DataFrame, rho: float) -> go.Figure:
    """Build the paired sensitivity surfaces.

    Parameters
    ----------
    is_s, oos_s
        In-sample and out-of-sample net Sharpe surfaces.
    rho
        Correlation between the two surfaces across all cells.

    Returns
    -------
    go.Figure
        Two heatmaps on a shared diverging scale, with the frozen point
        marked on each.

    Notes
    -----
    A shared colour scale and a shared zero midpoint, so the two panels are
    comparable by eye rather than each being normalised to its own range. The
    diverging palette puts the sign first, which is the thing that matters.
    """
    vmax = float(max(np.abs(is_s.to_numpy()).max(), np.abs(oos_s.to_numpy()).max()))

    fig = make_subplots(
        rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.07,
        subplot_titles=(
            "In-sample, 1980-2014 - where the choice was made",
            "Out-of-sample, 2015-2026 - never seen until after the freeze",
        ),
    )

    for j, surf in enumerate((is_s, oos_s), start=1):
        fig.add_trace(
            go.Heatmap(
                z=surf.to_numpy(),
                x=[f"{c:.1f}" for c in surf.columns],
                y=[str(i) for i in surf.index],
                zmid=0, zmin=-vmax, zmax=vmax,
                colorscale=[[0.0, "#d03b3b"], [0.5, "#f0efec"], [1.0, "#2a78d6"]],
                showscale=(j == 2),
                colorbar={
                    "title": {"text": "net Sharpe", "font": {"size": 12}},
                    "thickness": 14, "len": 0.86, "outlinewidth": 0,
                },
                hovertemplate="entry %{x}, window %{y}<br>Sharpe %{z:+.3f}<extra></extra>",
            ),
            row=1, col=j,
        )
        # Box the chosen cell using its integer position. On a categorical
        # axis Plotly accepts numeric coordinates, where category k sits at
        # k, so a cell spans k-0.5 to k+0.5. A shape anchored to the category
        # *labels* collapses to zero size and distorts the panel instead.
        xi = list(surf.columns).index(FROZEN_ENTRY)
        yi = list(surf.index).index(FROZEN_WINDOW)
        fig.add_shape(
            type="rect", row=1, col=j,
            x0=xi - 0.5, x1=xi + 0.5, y0=yi - 0.5, y1=yi + 0.5,
            line={"color": fx.INK, "width": 2.5}, fillcolor="rgba(0,0,0,0)",
        )
        fig.update_xaxes(title_text="entry z", row=1, col=j, dtick=5)

    fig.update_yaxes(title_text="z-score window (days)", row=1, col=1, dtick=2)

    fx.style(
        fig,
        "Small changes, same question, two periods",
        f"609 configurations each, exit fixed at {FROZEN_EXIT}. Entry in steps of 0.1, "
        f"window in steps of 10 days. The black box is the configuration that was "
        f"chosen and frozen.<br>Correlation between the two surfaces across all cells: "
        f"<b>{rho:+.3f}</b> - settings that scored well in-sample did slightly worse "
        f"out-of-sample, the opposite of a real effect.",
        height=660, showlegend=False,
    )
    fig.update_layout(margin={"l": 92, "r": 40, "t": 150, "b": 70})
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK})
    return fig


def build_exit_figure(exit_is: pd.Series, exit_oos: pd.Series) -> go.Figure:
    """Build the one-dimensional exit-threshold slice.

    Parameters
    ----------
    exit_is, exit_oos
        Net Sharpe against exit threshold, on each period.

    Returns
    -------
    go.Figure
        Both lines on one axis, with the frozen exit marked.
    """
    fig = go.Figure()
    for s, colour, name in (
        (exit_is, fx.INK_2, "in-sample"),
        (exit_oos, fx.CRITICAL, "out-of-sample"),
    ):
        fig.add_trace(
            go.Scatter(
                x=s.index, y=s, name=name, mode="lines+markers",
                line={"color": colour, "width": 2}, marker={"size": 7},
                hovertemplate=f"{name}: exit %{{x:.1f}}, Sharpe %{{y:+.3f}}<extra></extra>",
            )
        )
    fig.add_hline(y=0.0, line={"color": fx.BASELINE, "width": 1})
    fig.add_vline(
        x=FROZEN_EXIT, line={"color": fx.MUTED, "width": 1, "dash": "dash"},
        annotation_text="chosen exit", annotation_position="top",
        annotation_font={"color": fx.MUTED, "size": 11},
    )
    fx.style(
        fig,
        "The third parameter, swept on its own",
        f"Exit threshold from 0.0 to 1.4, with entry at {FROZEN_ENTRY} and a "
        f"{FROZEN_WINDOW}-day window held at their frozen values.",
        height=460,
    )
    fig.update_xaxes(title_text="exit z")
    fig.update_yaxes(title_text="net Sharpe")
    return fig


def main() -> None:
    """Run the fine scan on both periods and report how fragile the result is."""
    assert registry.events(kind="is_freeze"), "nothing was frozen; run phase2_grid first"
    assert registry.events(kind="oos_unlock"), "out-of-sample not yet unlocked"

    px_all = pairs.load_pair()
    px_is = pairs.in_sample(px_all)
    hr = spread.fit_hedge_ratio(px_is, log_prices=True)
    logger.info("hedge ratio unchanged: beta %.6f", hr.beta)

    logger.info("scanning %d x %d = %d cells on each period...",
                len(WINDOWS), len(ENTRIES), len(WINDOWS) * len(ENTRIES))
    is_s = scan(px_is, hr, "IS_sens")
    oos_s = scan(px_all, hr, "OOS_sens", start=pairs.SPLIT_DATE)

    centre_is = float(is_s.loc[FROZEN_WINDOW, FROZEN_ENTRY])
    centre_oos = float(oos_s.loc[FROZEN_WINDOW, FROZEN_ENTRY])
    logger.info(
        "frozen point reproduces: in-sample %+.4f, out-of-sample %+.4f",
        centre_is, centre_oos,
    )

    # (1) how much of the neighbourhood has the opposite sign
    flat_is = is_s.to_numpy().ravel()
    opposite = float((np.sign(flat_is) != np.sign(centre_is)).mean())

    # (2) how far before the in-sample result halves
    radius = steps_to_halve(is_s, FROZEN_ENTRY, FROZEN_WINDOW)

    # (3) where the frozen point ranks among its 609 neighbours
    rank = int((flat_is > centre_is).sum()) + 1
    pct = 100 * (1 - (rank - 1) / len(flat_is))

    # (4) do the two surfaces agree at all
    rho = float(np.corrcoef(flat_is, oos_s.to_numpy().ravel())[0, 1])

    logger.info("=== the brief's third bullet, answered with numbers ===")
    logger.info(
        "(1) %.0f%% of the 609 neighbouring configurations have the OPPOSITE sign "
        "to the chosen one", 100 * opposite,
    )
    logger.info(
        "(2) the in-sample Sharpe halves within %s grid step%s of the chosen point "
        "- that is %s of entry or %s days of window",
        radius, "" if radius == 1 else "s",
        f"{0.1 * radius:.1f}" if radius else "n/a",
        f"{10 * radius}" if radius else "n/a",
    )
    logger.info(
        "(3) the chosen point ranks %d of %d in the fine grid, the %.0fth percentile. "
        "It was the best of the coarse eighteen by construction; among its own "
        "neighbours it is unremarkable", rank, len(flat_is), pct,
    )
    logger.info(
        "(4) correlation between the in-sample and out-of-sample surfaces: %+.3f", rho,
    )
    direction = (
        "slightly WORSE out-of-sample, the opposite of what a real effect looks like"
        if rho < 0 else "slightly better out-of-sample"
    )
    logger.info("    -> settings that scored higher in-sample did %s", direction)
    logger.info(
        "    caveat: the 609 cells are not independent. Neighbouring configurations "
        "share most of their trades, so the effective sample behind this correlation "
        "is far smaller than 609 and its standard error is correspondingly larger. "
        "The honest reading of %+.3f is 'no usable relationship', not 'a reliable "
        "negative one'.", rho,
    )
    logger.info(
        "prediction written at 13:50 (point unremarkable, large minority of opposite "
        "sign, surface correlation in -0.2..+0.2): rank %d/%d and %.0f%% opposite sign "
        "held; the correlation landed at %+.3f, just outside the stated band and on "
        "the unfavourable side",
        rank, len(flat_is), 100 * opposite, rho,
    )

    # exit slice
    exit_is, exit_oos = {}, {}
    for e in EXITS:
        if e >= FROZEN_ENTRY:
            continue
        exit_is[e] = float(
            spread.run_config(
                px_is, hr, FROZEN_ENTRY, float(e), FROZEN_WINDOW, COST_BPS
            ).result.summary()["Sharpe"]
        )
        exit_oos[e] = float(
            spread.run_config_on_slice(
                px_all, hr, FROZEN_ENTRY, float(e), FROZEN_WINDOW,
                start=pairs.SPLIT_DATE, cost_bps=COST_BPS,
            ).result.summary()["Sharpe"]
        )
    s_is, s_oos = pd.Series(exit_is), pd.Series(exit_oos)
    logger.info(
        "exit slice, in-sample: %+.3f to %+.3f across exit 0.0-%.1f",
        s_is.min(), s_is.max(), s_is.index.max(),
    )

    registry.log_event(
        "sensitivity_scan",
        f"{2 * is_s.size} post-freeze runs across a fine entry x window grid on both "
        f"periods, plus {2 * len(s_is)} exit-slice runs. Not selection trials: the "
        f"configuration was frozen at 10:17:50 and run out-of-sample at 11:13:12. "
        f"Opposite sign in {100 * opposite:.0f}% of the neighbourhood; chosen point "
        f"ranks {rank}/{len(flat_is)}; IS/OOS surface correlation {rho:+.3f}.",
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    is_s.to_csv(TABLE_DIR / "phase2_sensitivity_is.csv")
    oos_s.to_csv(TABLE_DIR / "phase2_sensitivity_oos.csv")
    summary = pd.DataFrame([{
        "frozen_is_sharpe": centre_is,
        "frozen_oos_sharpe": centre_oos,
        "cells": len(flat_is),
        "pct_opposite_sign": 100 * opposite,
        "grid_steps_to_halve": radius,
        "rank_in_fine_grid": rank,
        "percentile": pct,
        "is_oos_surface_corr": rho,
        "is_surface_min": float(flat_is.min()),
        "is_surface_max": float(flat_is.max()),
        "oos_surface_min": float(oos_s.to_numpy().min()),
        "oos_surface_max": float(oos_s.to_numpy().max()),
    }])
    summary.to_csv(TABLE_DIR / "phase2_sensitivity.csv", index=False)
    (TABLE_DIR / "phase2_sensitivity.md").write_text(
        "# Parameter sensitivity: how much does the result depend on the exact choice?\n\n"
        f"{len(flat_is)} configurations on each period, entry 1.0-3.0 in steps of 0.1 "
        f"crossed with the z-score window 20-300 in steps of 10, exit held at "
        f"{FROZEN_EXIT}. Post-freeze: the configuration was selected at 10:17:50 and "
        f"run out-of-sample at 11:13:12, so nothing here revises anything.\n\n"
        + summary.T.rename(columns={0: "value"}).round(4).to_markdown()
        + "\n\n## Reading\n\n"
          f"- **{100 * opposite:.0f}% of neighbouring configurations carry the opposite "
          f"sign.** The chosen point sits in a landscape where the sign of the answer "
          f"flips from cell to cell.\n"
          f"- **The in-sample Sharpe halves within {radius} grid step"
          f"{'' if radius == 1 else 's'}**, i.e. {0.1 * (radius or 0):.1f} of entry or "
          f"{10 * (radius or 0)} days of window. That is the \"tiny change collapses "
          f"the result\" the brief asks about, with a number on it.\n"
          f"- **The chosen point ranks {rank} of {len(flat_is)}** among its own "
          f"neighbours. It won the coarse eighteen-point grid by construction; it is "
          f"not special.\n"
          f"- **The two surfaces correlate {rho:+.3f}.** Parameter settings that worked "
          f"in-sample carried essentially no information about what would work "
          f"out-of-sample. This is the clearest statement in the project that the "
          f"in-sample landscape was noise: not that the chosen point failed, but that "
          f"no point on that surface could have been chosen well.\n",
        encoding="utf-8",
    )

    fx.save(build_surface_figure(is_s, oos_s, rho), "phase2_sensitivity_fine")
    fx.save(build_exit_figure(s_is, s_oos), "phase2_exit_slice")
    logger.info("sensitivity scan complete")


if __name__ == "__main__":
    setup_logging()
    main()
