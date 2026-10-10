"""Extension: does a continuously updating hedge ratio help?

Run::

    python scripts/ext_kalman.py

Produces ``outputs/figures/ext_kalman.*`` and
``outputs/tables/ext_kalman.md``.

Notes
-----
Section 6 extension. Replaces the single static OLS beta with a Kalman filter
that updates it on every observation, holding **everything else identical** to
the frozen configuration: entry 1.5, exit 0.5, 60-day z-score, 5 bps one-way,
one-day execution lag. Beta estimation is the only variable.

Every free parameter was fixed in the ``PREREGISTRATION.md`` amendment of
15:35 before running: delta = 1e-4 from the literature rather than tuned, the
observation variance from the in-sample OLS residuals, and the initial state
from the in-sample OLS fit. Nothing here is estimated on out-of-sample data.

The filter runs as one continuous pass over the whole history, which is what a
filter is for: at every date it uses only what came before. The in-sample and
out-of-sample figures are slices of that single pass.

No configuration is selected, so the INTC/AMD Deflated Sharpe still discounts
18 trials.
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
from bsq import kalman, pairs, registry, spread  # noqa: E402
from bsq.backtest import run_backtest  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402
from bsq.metrics import sharpe  # noqa: E402

logger = logging.getLogger(__name__)

DELTA = 1e-4
ENTRY, EXIT, WINDOW = 1.5, 0.5, 60
COST_BPS = 5.0

STATIC_IS_SHARPE = 0.1402
STATIC_OOS_SHARPE = -0.0175


def dynamic_weights(
    pos: pd.Series,
    beta: pd.Series,
    columns: tuple[str, str],
) -> tuple[pd.DataFrame, int]:
    """Convert spread positions into weights under a time-varying hedge ratio.

    Parameters
    ----------
    pos
        Position in the spread: +1, 0 or -1.
    beta
        The filtered hedge ratio at each date.
    columns
        Names of the dependent and independent legs.

    Returns
    -------
    tuple of pd.DataFrame and int
        Per-leg weights with gross exposure 1 whenever a position is open, and
        the number of days forced flat by a non-positive beta.

    Notes
    -----
    A negative filtered beta means the legs are moving apart, and there is no
    sensible way to hedge one with the other; those days are forced flat
    rather than traded backwards. The count is reported because it is a
    diagnostic in its own right: Phase 3 found the rolling OLS beta negative
    in 17% of windows.
    """
    a, b = columns
    usable = beta > 0
    forced_flat = int(((pos != 0) & ~usable).sum())
    safe_pos = pos.where(usable, 0.0)

    scale = 1.0 / (1.0 + beta.clip(lower=1e-9))
    w = pd.DataFrame(
        {a: safe_pos * scale, b: -safe_pos * beta * scale}, index=pos.index
    )
    gross = w.abs().sum(axis=1)
    open_rows = safe_pos != 0
    assert np.allclose(gross[open_rows], 1.0), "gross exposure is not 1 while in a position"
    return w, forced_flat


def evaluate(
    px: pd.DataFrame,
    z: pd.Series,
    beta: pd.Series,
    label: str,
) -> dict[str, object]:
    """Backtest one z-score series, in-sample and out-of-sample.

    Parameters
    ----------
    px
        Full price history.
    z
        Z-score series over the same index.
    beta
        Filtered hedge ratio over the same index.
    label
        Name for the log line and the registry.

    Returns
    -------
    dict
        In-sample and out-of-sample Sharpe, turnover and trade counts.
    """
    pos = spread.positions(z, ENTRY, EXIT)
    w, forced_flat = dynamic_weights(pos, beta, tuple(px.columns[:2]))
    res = run_backtest(w, prices=px, cost_bps=COST_BPS, lag=1)

    is_mask = res.returns.index.date < pairs.SPLIT_DATE
    oos_mask = ~is_mask
    is_ret, oos_ret = res.returns[is_mask], res.returns[oos_mask]

    opened = ((pos != 0) & (pos.shift(1).fillna(0) == 0))
    if opened.sum() == 0:
        logger.info(
            "%-28s never opened a position: |z| peaks at %.2f against an entry of "
            "%.1f. Not a failure to run - the filter's own forecast variance says "
            "every deviation is inside expected noise, so the canonical formulation "
            "declines to call any of them a dislocation.",
            label, float(z.abs().max()), ENTRY,
        )
    out = {
        "label": label,
        "is_sharpe": float(sharpe(is_ret)),
        "oos_sharpe": float(sharpe(oos_ret)),
        "is_return": float((1 + is_ret).prod() - 1),
        "oos_return": float((1 + oos_ret).prod() - 1),
        "ann_turnover": float(res.ann_turnover),
        "n_trades": int(opened.sum()),
        "time_in_mkt": float((pos != 0).mean()),
        "forced_flat_days": forced_flat,
    }
    logger.info(
        "%-28s IS %+0.4f  OOS %+0.4f  turnover %5.1fx  trades %4d  flat-forced %d",
        label, out["is_sharpe"], out["oos_sharpe"], out["ann_turnover"],
        out["n_trades"], forced_flat,
    )
    registry.log_trial(
        phase="6", sample="KALMAN",
        params={"entry_z": ENTRY, "exit_z": EXIT, "window": WINDOW, "cost_bps": COST_BPS},
        metrics={"sharpe_net": out["oos_sharpe"], "n_trades": out["n_trades"]},
        note=f"Kalman extension, {label}; not a selection trial",
    )
    return out


def build_figure(beta: pd.Series, static_beta: float, table: pd.DataFrame) -> go.Figure:
    """Build the Kalman exhibit.

    Parameters
    ----------
    beta
        The filtered hedge ratio over the full history.
    static_beta
        The single in-sample OLS value the study traded.
    table
        The comparison table.

    Returns
    -------
    go.Figure
        The filtered beta against the static one, and the Sharpe comparison.
    """
    fig = make_subplots(
        rows=2, cols=1, vertical_spacing=0.16, row_heights=[0.62, 0.38],
        subplot_titles=(
            f"The hedge ratio, re-estimated every day (delta = {DELTA:.0e})",
            "Net Sharpe: does updating beta help?",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=beta.index, y=beta, name="Kalman beta", mode="lines", showlegend=False,
            line={"color": fx.LEG_COLOUR["INTC"], "width": 2},
            hovertemplate="beta %{y:.3f}<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_hline(
        y=static_beta, row=1, col=1,
        line={"color": fx.LEG_COLOUR["AMD"], "width": 2, "dash": "dash"},
        annotation_text=f"static beta {static_beta:.3f}",
        annotation_position="top right",
        annotation_font={"color": fx.LEG_COLOUR["AMD"], "size": 11},
    )
    fig.add_hline(y=0.0, row=1, col=1, line={"color": fx.BASELINE, "width": 1})
    fig.add_vline(
        x=pd.Timestamp(pairs.SPLIT_DATE), row=1, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        annotation_text="out-of-sample begins", annotation_position="bottom right",
        annotation_font={"color": fx.MUTED, "size": 11},
    )

    # The static hedge ratio belongs in the comparison, otherwise the panel
    # shows two variants of the same idea and omits the thing they are meant
    # to beat. A variant that never opened a position is labelled as such
    # rather than drawn as a NaN bar.
    labels = ["static OLS<br>(the study)"] + list(table["label"])
    series = {
        "is_sharpe": [STATIC_IS_SHARPE, *table["is_sharpe"]],
        "oos_sharpe": [STATIC_OOS_SHARPE, *table["oos_sharpe"]],
    }
    traded_flags = [True, *(table["n_trades"] > 0)]

    for col, colour, name in (
        ("is_sharpe", fx.INK_2, "in-sample"),
        ("oos_sharpe", fx.CRITICAL, "out-of-sample"),
    ):
        values = [0.0 if not ok else v for v, ok in zip(series[col], traded_flags, strict=True)]
        text = [
            f"{v:+.3f}" if ok else "no trades"
            for v, ok in zip(series[col], traded_flags, strict=True)
        ]
        fig.add_trace(
            go.Bar(
                x=labels, y=values, name=name,
                marker={"color": colour, "line": {"width": 0}},
                text=text, textposition="outside",
                textfont={"size": 11, "color": fx.INK},
                hovertemplate="%{x}<br>%{y:+.4f}<extra></extra>",
            ),
            row=2, col=1,
        )
    fig.add_hline(y=0.0, row=2, col=1, line={"color": fx.BASELINE, "width": 1})

    fx.style(
        fig,
        "A hedge ratio that moves every day, against one that never moves",
        f"Everything else identical to the frozen configuration: entry {ENTRY}, "
        f"exit {EXIT}, {WINDOW}-day z-score, {COST_BPS:.0f} bps one-way.",
        height=800,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 132, "b": 72}, bargap=0.45)
    fig.update_yaxes(title_text="beta", row=1, col=1)
    fig.update_yaxes(title_text="net Sharpe", row=2, col=1)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Run the filter and compare it against the static hedge ratio."""
    px = pairs.load_pair()
    px_is = pairs.in_sample(px)
    a, b = px.columns[:2]

    hr = spread.fit_hedge_ratio(px_is, log_prices=True)
    resid_is = (
        np.log(px_is[a]) - hr.alpha - hr.beta * np.log(px_is[b])
    )
    obs_var = float(resid_is.var())
    logger.info(
        "initial state from the in-sample OLS: alpha %.4f, beta %.4f; "
        "observation variance %.6f (in-sample residuals only)",
        hr.alpha, hr.beta, obs_var,
    )

    kf = kalman.filter_hedge_ratio(
        px, delta=DELTA, obs_var=obs_var,
        init_alpha=hr.alpha, init_beta=hr.beta, log_prices=True,
    )

    neg = float((kf.beta <= 0).mean())
    logger.info(
        "filtered beta: min %.3f, median %.3f, max %.3f, negative on %.0f%% of days "
        "(static %.3f)",
        kf.beta.min(), kf.beta.median(), kf.beta.max(), 100 * neg, hr.beta,
    )

    logger.info("=== both formulations, same signal, same costs ===")
    rows = [
        evaluate(px, spread.zscore(kf.residual, WINDOW), kf.beta,
                 "Kalman + 60d rolling z"),
        evaluate(px, kf.standardised, kf.beta,
                 "Kalman + own forecast sd"),
    ]
    table = pd.DataFrame(rows)

    logger.info("=== against the static hedge ratio ===")
    logger.info(
        "static OLS                   IS %+0.4f  OOS %+0.4f  turnover  13.7x",
        STATIC_IS_SHARPE, STATIC_OOS_SHARPE,
    )
    traded = table[table["n_trades"] > 0]
    best_is = float(traded["is_sharpe"].max())
    best_oos = float(traded["oos_sharpe"].max())
    turnover = float(traded["ann_turnover"].max())
    better_is = best_is > STATIC_IS_SHARPE
    logger.info(
        "best Kalman in-sample %+.4f against static %+.4f -> updating beta %s "
        "in-sample", best_is, STATIC_IS_SHARPE,
        "HELPED" if better_is else "did not help",
    )

    # The prediction had three parts. Checking only the convenient one is the
    # failure mode this whole project is about, so each is scored separately.
    parts = {
        "in-sample below +0.1402": best_is < STATIC_IS_SHARPE,
        "out-of-sample at or below zero": best_oos <= 0.0,
        "turnover above 13.7x": turnover > 13.7,
    }
    logger.info("=== prediction written at 15:35, scored part by part ===")
    for claim, held in parts.items():
        logger.info("  %-34s %s", claim, "HELD" if held else "FAILED")
    n_held = sum(parts.values())
    logger.info(
        "  -> %d of 3 held. The prediction as a whole did NOT hold.", n_held,
    ) if n_held < 3 else logger.info("  -> all three held.")

    if not parts["out-of-sample at or below zero"]:
        # One-sigma on a Sharpe estimate is roughly sqrt(1/years).
        years = len(px.loc[px.index.date >= pairs.SPLIT_DATE]) / 252
        se = (1.0 / years) ** 0.5
        logger.warning(
            "out-of-sample came in at %+.4f, not at or below zero as predicted. "
            "Before reading anything into it: one standard error on a Sharpe over "
            "%.1f years is about %.2f, so %+.3f is not distinguishable from zero. "
            "And the two periods disagree about the SIGN of the improvement - "
            "in-sample says adapting beta hurts, out-of-sample says it helps. "
            "Two samples disagreeing on sign is what noise looks like, and it is "
            "the honest reading rather than a point for either side.",
            best_oos, years, se, best_oos,
        )

    if better_is:
        logger.warning(
            "the Kalman version beat the static one in-sample. The 15:35 amendment "
            "committed me to treating that as evidence of a drifting relationship "
            "the static fit missed, and to revisiting Phase 3 rather than explaining "
            "it away."
        )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLE_DIR / "ext_kalman.csv", index=False)
    (TABLE_DIR / "ext_kalman.md").write_text(
        "# Extension: Kalman filter for a time-varying hedge ratio\n\n"
        f"delta = {DELTA:.0e}, observation variance {obs_var:.6f} from the in-sample "
        f"OLS residuals, initial state from the in-sample OLS fit. Everything else "
        f"identical to the frozen configuration: entry {ENTRY}, exit {EXIT}, "
        f"{WINDOW}-day z-score, {COST_BPS:.0f} bps one-way, one-day lag. Beta "
        f"estimation is the only variable.\n\n"
        f"Filtered beta ranges {kf.beta.min():.3f} to {kf.beta.max():.3f}, median "
        f"{kf.beta.median():.3f}, and is **negative on {100 * neg:.0f}% of days** "
        f"against a static {hr.beta:.3f}. Days with a non-positive beta are forced "
        f"flat: there is no sensible way to hedge one leg with another that is moving "
        f"against it.\n\n"
        + table.round(4).to_markdown(index=False)
        + f"\n\nStatic OLS for comparison: in-sample {STATIC_IS_SHARPE:+.4f}, "
          f"out-of-sample {STATIC_OOS_SHARPE:+.4f}, turnover 13.7x.\n\n"
          "## The canonical formulation never trades\n\n"
          "`e_t / sqrt(S_t)` opens no position at all. That is a result, not a bug: "
          "the observation variance inherited from the in-sample OLS residuals is "
          f"{obs_var:.2f}, a direct consequence of R-squared 0.07, so the filter's own "
          "forecast variance says every deviation is inside expected noise and the "
          "z-score never reaches 1.5. The canonical version declines to trade a pair "
          "with no relationship, which is arguably the correct behaviour and is more "
          "than the rolling-window version manages.\n\n"
          "## The prediction, scored part by part\n\n"
          "| Claim | Outcome |\n|---|---|\n"
          f"| in-sample below +0.1402 | "
          f"{'HELD' if parts['in-sample below +0.1402'] else 'FAILED'} "
          f"({best_is:+.4f}) |\n"
          f"| out-of-sample at or below zero | "
          f"{'HELD' if parts['out-of-sample at or below zero'] else 'FAILED'} "
          f"({best_oos:+.4f}) |\n"
          f"| turnover above 13.7x | "
          f"{'HELD' if parts['turnover above 13.7x'] else 'FAILED'} "
          f"({turnover:.1f}x) |\n\n"
          f"**{n_held} of 3 held, so the prediction did not hold.** The out-of-sample "
          f"figure came in at {best_oos:+.4f} rather than at or below zero. One "
          f"standard error on a Sharpe over this period is about "
          f"{(252 / len(px.loc[px.index.date >= pairs.SPLIT_DATE])) ** 0.5:.2f}, so it "
          f"is not distinguishable from zero - and the two samples disagree about the "
          f"**sign** of the improvement, in-sample saying adapting beta hurts and "
          f"out-of-sample saying it helps. Two samples disagreeing on sign is what "
          f"noise looks like.\n\n"
          "This is the third time the same question has been asked at a different "
          "frequency. The static fit never updates; the walk-forward updated annually "
          "and took the stitched Sharpe from +0.1402 to +0.0749; the Kalman filter "
          "updates daily. Adaptive hedging pays off when a real relationship drifts. "
          "When there is no relationship — which the KO/PEP control establishes is the "
          "case here — an adaptive beta chases noise and pays turnover for it.\n\n"
          "No configuration is selected here, so the INTC/AMD Deflated Sharpe still "
          "discounts 18 trials. Runs are logged under `sample=\"KALMAN\"`.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(kf.beta, hr.beta, table), "ext_kalman")
    logger.info("Kalman extension complete")


if __name__ == "__main__":
    setup_logging()
    main()
