"""Phase 5: what would this procedure have found in pure noise?

Run::

    python scripts/phase5_bootstrap.py

Produces ``outputs/figures/phase5_null.*`` and
``outputs/tables/phase5_bootstrap.{csv,md}``.

Notes
-----
In-sample only, so this runs before the out-of-sample unlock and settles
pre-registered condition (3) without touching the withheld period.

Two tests on the same 1000 joint block-bootstrap paths, both declared in the
``PREREGISTRATION.md`` amendment of 10:40 before any of this was computed:

A
    the frozen configuration alone, against the distribution of what that one
    configuration earns on noise.
B
    the entire procedure mirrored -- re-fit the hedge ratio on each synthetic
    path, run all eighteen declared configurations, keep the best -- against
    the distribution of synthetic bests.

B is the one that settles condition (3), because B is what was actually done.
Comparing a hand-picked winner against a null that was not allowed to pick a
winner is the comparison that makes overfitted strategies look significant.

No trials are added: the eighteen declared configurations are re-run on
synthetic data, never on new real data.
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
from bsq import pairs, simulate, spread  # noqa: E402
from bsq.config import RAW_DIR, TABLE_DIR, setup_logging  # noqa: E402
from bsq.spread import SpreadError  # noqa: E402

logger = logging.getLogger(__name__)

N_PATHS = 1000
BLOCK = 10
SEED = 20261010
COST_BPS = 5.0

ENTRIES = (1.5, 2.0, 2.5)
EXITS = (0.0, 0.5)
WINDOWS = (60, 120, 250)
FROZEN = (1.5, 0.5, 60)

GRID = list(itertools.product(ENTRIES, EXITS, WINDOWS))


def evaluate_path(px: pd.DataFrame) -> tuple[float, float] | None:
    """Run the full procedure on one price path.

    Parameters
    ----------
    px
        A two-column price frame, real or synthetic.

    Returns
    -------
    tuple of float, or None
        ``(frozen_sharpe, best_of_grid_sharpe)``, or ``None`` if the path
        admits no usable hedge ratio.

    Notes
    -----
    The hedge ratio is re-fitted here rather than passed in, so a synthetic
    path goes through exactly the same steps the real data did, beta
    estimation included. A path whose fitted beta is not positive is one where
    the procedure would have stopped rather than traded, so it returns
    ``None`` and is excluded from the null, with the count reported. That
    makes the null conditional on the procedure getting as far as a tradeable
    spread, which is the same condition the real result satisfied.
    """
    try:
        hr = spread.fit_hedge_ratio(px, log_prices=True)
    except SpreadError:
        return None

    sharpes = {}
    for entry, exit_, window in GRID:
        cfg = spread.run_config(px, hr, entry, exit_, window, cost_bps=COST_BPS)
        sharpes[(entry, exit_, window)] = float(cfg.result.summary()["Sharpe"])

    return sharpes[FROZEN], max(sharpes.values())


def build_figure(
    null_a: np.ndarray,
    null_b: np.ndarray,
    observed: float,
    p_a: float,
    p_b: float,
    skipped: int,
) -> go.Figure:
    """Build the Phase 5 exhibit: two null distributions and where we landed.

    Parameters
    ----------
    null_a, null_b
        Sharpe ratios from the two tests across the synthetic paths.
    observed
        The realised in-sample net Sharpe.
    p_a, p_b
        The two empirical p-values.
    skipped
        Paths excluded because the procedure could not fit a positive beta.

    Returns
    -------
    go.Figure
        Two panels sharing an x axis, each a histogram of the null with the
        realised value marked.

    Notes
    -----
    One axis per panel and a shared x scale, so the two nulls are directly
    comparable by eye: the point of the figure is that panel B's distribution
    sits visibly to the right of panel A's, which is the selection effect made
    visible.
    """
    lo = min(null_a.min(), null_b.min(), observed) - 0.05
    hi = max(null_a.max(), null_b.max(), observed) + 0.05

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.14,
        subplot_titles=(
            f"Test A - the frozen configuration on noise.  p = {p_a:.3f}",
            f"Test B - the whole procedure on noise: fit beta, try 18, keep the best."
            f"  p = {p_b:.3f}",
        ),
    )

    for row, (null, colour) in enumerate(
        ((null_a, fx.MUTED), (null_b, fx.LEG_COLOUR["AMD"])), start=1
    ):
        fig.add_trace(
            go.Histogram(
                x=null, nbinsx=60, name="null", showlegend=False,
                marker={"color": colour, "line": {"width": 0}},
                opacity=0.85,
                hovertemplate="Sharpe %{x:.3f}<br>%{y} paths<extra></extra>",
            ),
            row=row, col=1,
        )
        fig.add_vline(
            x=observed, row=row, col=1,
            line={"color": fx.CRITICAL, "width": 2},
        )
        # Place labels against the tallest bar rather than against the axis
        # domain: a domain yref needs a different spelling on the first
        # subplot than on the others, and getting it wrong is a crash at
        # render time rather than a visible mistake.
        counts, _ = np.histogram(null, bins=60, range=(lo, hi))
        top = float(counts.max())

        frac = float((null >= observed).mean())
        fig.add_annotation(
            x=observed, y=top, row=row, col=1,
            text=f"<b>realised +{observed:.3f}</b><br>"
                 f"{100 * frac:.0f}% of noise paths beat it",
            showarrow=False, xanchor="left", xshift=8,
            font={"color": fx.CRITICAL, "size": 12}, align="left",
        )
        # Three quarters of the way up rather than at the top: in panel B the
        # median sits to the right of the realised value, and at equal height
        # the two labels collide.
        fig.add_annotation(
            x=float(np.median(null)), y=0.72 * top, row=row, col=1,
            text=f"median of the null {np.median(null):+.3f}", showarrow=True,
            arrowhead=0, arrowwidth=1, arrowcolor=fx.INK_2, ax=0, ay=-22,
            xanchor="center", font={"color": fx.INK_2, "size": 11},
        )

    fig.update_xaxes(range=[lo, hi], title_text="in-sample net Sharpe", row=2, col=1)
    fig.update_yaxes(title_text="paths", row=1, col=1)
    fig.update_yaxes(title_text="paths", row=2, col=1)

    fx.style(
        fig,
        "The same research procedure, applied to noise",
        f"<b>{len(null_a)} usable paths of {N_PATHS} drawn</b> - the other {skipped} "
        f"are excluded because the procedure could not fit a positive hedge ratio on "
        f"them at all.<br>{BLOCK}-day blocks taken from both legs at once, so "
        f"correlation and volatility clustering survive and only the long-run "
        f"relationship dies.",
        height=700, showlegend=False,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 158, "b": 60}, bargap=0.02)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Build the null distributions and test the realised result against them."""
    px = pairs.in_sample(pairs.load_pair())
    rets = px.pct_change().dropna()
    start = px.iloc[0]

    real = evaluate_path(px)
    assert real is not None, "the real path must admit a hedge ratio"
    obs_frozen, obs_best = real
    logger.info(
        "realised in-sample: frozen config %+.4f, best of 18 %+.4f",
        obs_frozen, obs_best,
    )
    assert abs(obs_frozen - 0.1402) < 1e-3, (
        f"frozen config no longer reproduces Phase 2b's +0.1402 (got {obs_frozen:.4f})"
    )
    assert abs(obs_best - obs_frozen) < 1e-9, "the frozen config should be the grid best"

    rng = np.random.default_rng(SEED)
    logger.info(
        "running %d bootstrap paths x %d configurations (seed %d)...",
        N_PATHS, len(GRID), SEED,
    )

    # Boundary checkpoint: the nulls are expensive to regenerate and are the
    # input to every downstream number and label, so they are written once and
    # reloaded on a re-render rather than resampled.
    ckpt = RAW_DIR / f"phase5_null_{N_PATHS}_{BLOCK}_{SEED}.pkl"
    if ckpt.exists():
        saved = pd.read_pickle(ckpt)
        null_a = saved["frozen"].to_numpy()
        null_b = saved["best"].to_numpy()
        skipped = int(saved.attrs["skipped"])
        logger.info("reusing null checkpoint %s (%d paths)", ckpt.name, len(null_a))
        return _report(px, rets, null_a, null_b, skipped, obs_frozen, obs_best)

    null_frozen, null_best, skipped = [], [], 0
    for i in range(1, N_PATHS + 1):
        boot = simulate.joint_block_bootstrap(rets, block=BLOCK, rng=rng)
        synth = simulate.prices_from_returns(boot, start)
        out = evaluate_path(synth)
        if out is None:
            skipped += 1
            continue
        null_frozen.append(out[0])
        null_best.append(out[1])
        if i % 200 == 0:
            logger.info("  %4d/%d paths", i, N_PATHS)

    null_a = np.array(null_frozen)
    null_b = np.array(null_best)
    frame = pd.DataFrame({"frozen": null_a, "best": null_b})
    frame.attrs["skipped"] = skipped
    frame.to_pickle(ckpt)
    logger.info("null checkpoint -> %s", ckpt.name)
    return _report(px, rets, null_a, null_b, skipped, obs_frozen, obs_best)


def _report(
    px: pd.DataFrame,
    rets: pd.DataFrame,
    null_a: np.ndarray,
    null_b: np.ndarray,
    skipped: int,
    obs_frozen: float,
    obs_best: float,
) -> None:
    """Report the two tests and write the figure and table.

    Parameters
    ----------
    px, rets
        In-sample prices and returns, for the autocorrelation diagnostic.
    null_a, null_b
        The two null distributions.
    skipped
        Paths excluded for a non-positive fitted beta.
    obs_frozen, obs_best
        The realised statistics.
    """
    logger.info(
        "%d paths usable, %d of %d skipped for a non-positive fitted beta",
        len(null_a), skipped, N_PATHS,
    )
    logger.info(
        "    those %d are evidence, not bookkeeping: on %.0f%% of paths with this "
        "pair's correlation and volatility but no long-run relationship, the "
        "procedure cannot even produce a tradeable spread. The real data cleared "
        "that first hurdle, and clearing it carries no information - %.0f%% of pure "
        "noise clears it too.",
        skipped, 100 * skipped / N_PATHS, 100 * len(null_a) / N_PATHS,
    )

    p_a = simulate.empirical_pvalue(obs_frozen, null_a)
    p_b = simulate.empirical_pvalue(obs_best, null_b)

    logger.info("--- Test A: the frozen configuration on noise ---")
    logger.info(
        "null Sharpe: median %+.4f, sd %.4f, 95th pct %+.4f, max %+.4f",
        np.median(null_a), null_a.std(), np.percentile(null_a, 95), null_a.max(),
    )
    logger.info("realised %+.4f  ->  p = %.4f", obs_frozen, p_a)

    logger.info("--- Test B: the whole procedure on noise ---")
    logger.info(
        "null best-of-18 Sharpe: median %+.4f, sd %.4f, 95th pct %+.4f, max %+.4f",
        np.median(null_b), null_b.std(), np.percentile(null_b, 95), null_b.max(),
    )
    logger.info("realised %+.4f  ->  p = %.4f", obs_best, p_b)
    logger.info(
        "selection effect: picking the best of 18 lifts the median null Sharpe "
        "from %+.4f to %+.4f, a free %+.4f for trying harder on pure noise",
        np.median(null_a), np.median(null_b),
        np.median(null_b) - np.median(null_a),
    )

    # Why is the null centred well above zero? A mean-reversion strategy on a
    # series with no structure should earn nothing before costs. It earns
    # +0.10 here because block resampling preserves what happens *inside* a
    # block, and the spread mean-reverts at the daily horizon even though it
    # wanders at the multi-year one.
    hr_real = spread.fit_hedge_ratio(px, log_prices=True)
    dspread = spread.build_spread(px, hr_real).diff().dropna()
    logger.info("--- why the null sits above zero ---")
    logger.info(
        "daily change in the spread, autocorrelation: lag1 %+.4f, lag2 %+.4f, lag3 %+.4f",
        dspread.autocorr(1), dspread.autocorr(2), dspread.autocorr(3),
    )
    logger.info(
        "individual legs, lag1: %s %+.4f, %s %+.4f (positive, i.e. the legs "
        "themselves do not mean-revert daily)",
        px.columns[0], rets[px.columns[0]].autocorr(1),
        px.columns[1], rets[px.columns[1]].autocorr(1),
    )
    logger.info(
        "the spread reverts day to day while wandering decade to decade, and "
        "10-day blocks keep the first while destroying the second. That short-"
        "horizon reversion, not cointegration, is what the signal is harvesting "
        "- and the null harvests exactly as much of it."
    )

    logger.info("--- pre-registered condition (3): bootstrap p < 0.05 ---")
    verdict = "MET" if p_b < 0.05 else "NOT MET"
    logger.info("Test B p = %.4f  ->  condition (3) %s", p_b, verdict)
    logger.info(
        "prediction written at 10:40 was p between 0.3 and 0.6 and condition (3) "
        "failing: %s",
        "held" if (0.3 <= p_b <= 0.6) else f"p landed at {p_b:.3f}, outside that range",
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    out = pd.DataFrame([
        {
            "test": "A: frozen config", "observed": obs_frozen,
            "null_median": float(np.median(null_a)), "null_sd": float(null_a.std()),
            "null_p95": float(np.percentile(null_a, 95)), "null_max": float(null_a.max()),
            "p_value": p_a, "n_paths": len(null_a),
        },
        {
            "test": "B: whole procedure", "observed": obs_best,
            "null_median": float(np.median(null_b)), "null_sd": float(null_b.std()),
            "null_p95": float(np.percentile(null_b, 95)), "null_max": float(null_b.max()),
            "p_value": p_b, "n_paths": len(null_b),
        },
    ])
    out.to_csv(TABLE_DIR / "phase5_bootstrap.csv", index=False)
    (TABLE_DIR / "phase5_bootstrap.md").write_text(
        "# Phase 5: the procedure against its own null\n\n"
        f"**{len(null_a)} usable paths of {N_PATHS} drawn**, {BLOCK}-day blocks, "
        f"seed {SEED}.\n\n"
        f"The {skipped} excluded paths are a finding, not bookkeeping. On "
        f"{100 * skipped / N_PATHS:.0f}% of synthetic paths carrying this pair's "
        f"correlation and volatility clustering but no long-run relationship, the "
        f"procedure cannot fit a positive hedge ratio and so never reaches a "
        f"tradeable spread at all. The real data did clear that first hurdle, and "
        f"clearing it carries no information, because {100 * len(null_a) / N_PATHS:.0f}% "
        f"of pure noise clears it too. The null below is therefore conditional on "
        f"getting that far, which is the same condition the real result satisfied.\n\n"
        + out.round(4).to_markdown(index=False)
        + f"\n\nPre-registered condition (3), bootstrap p < 0.05: **{verdict}** "
          f"(Test B p = {p_b:.4f}).\n\n"
          f"Selecting the best of eighteen lifts the median null Sharpe from "
          f"{np.median(null_a):+.4f} to {np.median(null_b):+.4f} on pure noise. "
          f"That difference is the price of searching, and it is paid whether or "
          f"not there is anything to find.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(null_a, null_b, obs_best, p_a, p_b, skipped), "phase5_null")
    logger.info("phase 5 complete. The out-of-sample period has still not been touched.")


if __name__ == "__main__":
    setup_logging()
    main()
