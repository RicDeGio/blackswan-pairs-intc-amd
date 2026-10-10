"""Phase 2b: run the eighteen pre-registered configurations, in-sample only.

Run::

    python scripts/phase2_grid.py

Produces ``outputs/figures/phase2_sensitivity.*``,
``outputs/tables/phase2_grid.{csv,md}``, and eighteen rows in
``outputs/experiments.sqlite``.

Notes
-----
The grid is exactly the one declared in ``PREREGISTRATION.md``: entry in
{1.5, 2.0, 2.5}, exit in {0.0, 0.5}, window in {60, 120, 250}. Every run is
written to the experiment registry as it happens, so the trial count behind
the Deflated Sharpe is a query against the database rather than a number
recalled at the end of the day.

This script does not touch the out-of-sample period. It ends by naming the
configuration the pre-registered selection rule picks -- highest in-sample net
Sharpe -- and logging it as frozen. Unlocking happens in a separate script, so
that freezing and peeking cannot occur in the same run.
"""
from __future__ import annotations

import itertools
import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, registry, spread  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402
from bsq.metrics import deflated_sharpe, psr  # noqa: E402

logger = logging.getLogger(__name__)

ENTRIES = (1.5, 2.0, 2.5)
EXITS = (0.0, 0.5)
WINDOWS = (60, 120, 250)
COST_BPS = 5.0


def run_grid(px: pd.DataFrame, hr: spread.HedgeRatio) -> pd.DataFrame:
    """Evaluate every declared configuration and log each one as it runs.

    Parameters
    ----------
    px
        In-sample price frame.
    hr
        Hedge ratio, fitted in-sample.

    Returns
    -------
    pd.DataFrame
        One row per configuration, with the metrics the selection rule and the
        sensitivity analysis need.
    """
    rows = []
    combos = list(itertools.product(ENTRIES, EXITS, WINDOWS))
    assert len(combos) == 18, f"grid is {len(combos)} configurations, expected 18"

    for i, (entry, exit_, window) in enumerate(combos, 1):
        cfg = spread.run_config(px, hr, entry, exit_, window, cost_bps=COST_BPS)
        s = cfg.result.summary()
        metrics = {
            "sharpe_net": float(s["Sharpe"]),
            "sharpe_gross": float(cfg.result.gross_sharpe),
            "total_return": float(s["Total return"]),
            "max_dd": float(s["Max drawdown"]),
            "n_trades": cfg.n_trades,
        }
        registry.log_trial(
            phase="2", sample="IS", params={**cfg.params, "cost_bps": COST_BPS},
            metrics=metrics, note="pre-registered grid",
        )
        rows.append({
            "entry": entry, "exit": exit_, "window": window,
            "sharpe_net": metrics["sharpe_net"],
            "sharpe_gross": metrics["sharpe_gross"],
            "cagr": float(s["CAGR"]),
            "max_dd": metrics["max_dd"],
            "n_trades": cfg.n_trades,
            "time_in_mkt": cfg.time_in_market,
            "ann_turnover": float(cfg.result.ann_turnover),
        })
        logger.info(
            "[%2d/18] entry %.1f exit %.1f window %3d -> net Sharpe %+6.3f, "
            "%4d trades, %4.0f%% in market",
            i, entry, exit_, window, metrics["sharpe_net"], cfg.n_trades,
            100 * cfg.time_in_market,
        )

    return pd.DataFrame(rows)


def build_sensitivity_figure(grid: pd.DataFrame) -> go.Figure:
    """Build the parameter-sensitivity exhibit.

    Parameters
    ----------
    grid
        The grid results.

    Returns
    -------
    go.Figure
        One heatmap panel per exit threshold, entry on one axis and window on
        the other, coloured by in-sample net Sharpe.

    Notes
    -----
    A diverging scale with a neutral midpoint at zero, because the sign of a
    Sharpe ratio is the thing a reader looks for first and a sequential ramp
    would hide it. The two poles are the documented diverging pair (blue for
    positive, red for negative) with a grey midpoint; every cell is also
    labelled with its value, so the reading never depends on colour alone.
    """
    exits = sorted(grid["exit"].unique())
    vmax = float(grid["sharpe_net"].abs().max())

    fig = make_subplots(
        rows=1, cols=len(exits), shared_yaxes=True, horizontal_spacing=0.07,
        subplot_titles=[f"exit at z = {e:.1f}" for e in exits],
    )

    for j, e in enumerate(exits, 1):
        block = grid[grid["exit"] == e].pivot(
            index="window", columns="entry", values="sharpe_net"
        )
        fig.add_trace(
            go.Heatmap(
                z=block.to_numpy(),
                x=[f"{c:.1f}" for c in block.columns],
                y=[str(i) for i in block.index],
                zmid=0, zmin=-vmax, zmax=vmax,
                colorscale=[[0.0, "#d03b3b"], [0.5, "#f0efec"], [1.0, "#2a78d6"]],
                showscale=(j == len(exits)),
                colorbar={
                    "title": {"text": "net Sharpe", "font": {"size": 12}},
                    "thickness": 14, "len": 0.85, "outlinewidth": 0,
                },
                text=[[f"{v:+.2f}" for v in row] for row in block.to_numpy()],
                texttemplate="%{text}",
                textfont={"size": 13, "color": fx.INK},
                hovertemplate="entry %{x}, window %{y}<br>net Sharpe %{z:+.3f}<extra></extra>",
                xgap=2, ygap=2,
            ),
            row=1, col=j,
        )
        fig.update_xaxes(title_text="entry z", row=1, col=j)

    fig.update_yaxes(title_text="z-score window (days)", row=1, col=1)
    fx.style(
        fig,
        "All eighteen declared configurations, in-sample",
        f"Net of {COST_BPS:.0f} bps one-way costs. Median net Sharpe "
        f"{grid['sharpe_net'].median():+.3f}, best {grid['sharpe_net'].max():+.3f}, "
        f"worst {grid['sharpe_net'].min():+.3f}.",
        height=480, showlegend=False,
    )
    fig.update_layout(margin={"l": 92, "r": 40, "t": 118, "b": 64})
    for ann in fig.layout.annotations[: len(exits)]:
        ann.update(font={"size": 13, "color": fx.INK})
    return fig


def main() -> None:
    """Run the grid, report its spread of outcomes, and freeze one config."""
    px = pairs.in_sample(pairs.load_pair())
    hr = spread.fit_hedge_ratio(px, log_prices=True)

    before = registry.trial_count()
    assert before == 0, (
        f"registry already holds {before} trials; the declared grid must be "
        "the first thing logged. Delete outputs/experiments.sqlite to re-run."
    )

    grid = run_grid(px, hr)
    assert registry.trial_count(phase="2", sample="IS") == 18

    grid = grid.sort_values("sharpe_net", ascending=False).reset_index(drop=True)
    logger.info("--- all eighteen, best first ---")
    logger.info("\n%s", grid.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    med = float(grid["sharpe_net"].median())
    best = grid.iloc[0]
    n_positive = int((grid["sharpe_net"] > 0).sum())

    logger.info("--- what the grid as a whole says ---")
    logger.info("median net Sharpe across 18 configs: %+.3f", med)
    logger.info("configurations with a positive net Sharpe: %d of 18", n_positive)
    logger.info("spread of net Sharpe: %+.3f to %+.3f (sd %.3f)",
                grid["sharpe_net"].min(), grid["sharpe_net"].max(),
                grid["sharpe_net"].std())

    # Re-run the winner to get its return series for the deflation statistics.
    cfg = spread.run_config(
        px, hr, float(best["entry"]), float(best["exit"]), int(best["window"]),
        cost_bps=COST_BPS,
    )
    n_trials = registry.trial_count()
    sr_std = float(grid["sharpe_net"].std())
    dsr = deflated_sharpe(cfg.result.returns, n_trials=n_trials, sr_trials_std=sr_std)
    p = psr(cfg.result.returns, sr_benchmark=0.0)

    logger.info("--- the configuration the pre-registered rule selects ---")
    logger.info(
        "entry %.1f, exit %.1f, window %d: in-sample net Sharpe %+.3f",
        best["entry"], best["exit"], best["window"], best["sharpe_net"],
    )
    logger.info("  trades %d, time in market %.0f%%, annual turnover %.1fx, max DD %.1f%%",
                int(best["n_trades"]), 100 * best["time_in_mkt"],
                best["ann_turnover"], 100 * best["max_dd"])
    logger.info("  Probabilistic Sharpe (vs 0): %.3f", p)
    logger.info(
        "  Deflated Sharpe, discounting %d trials with sd %.3f: %.3f",
        n_trials, sr_std, dsr,
    )
    logger.info(
        "  -> the Deflated Sharpe is the honest one: it asks whether the best "
        "of %d tries beats what %d tries would produce on noise alone", n_trials, n_trials,
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    grid.to_csv(TABLE_DIR / "phase2_grid.csv", index=False)
    (TABLE_DIR / "phase2_grid.md").write_text(
        "# Phase 2b: the eighteen declared configurations, in-sample\n\n"
        f"Net of {COST_BPS:.0f} bps one-way costs, execution lagged one day.\n"
        f"Median net Sharpe {med:+.3f}; {n_positive} of 18 positive.\n\n"
        + grid.round(4).to_markdown(index=False)
        + f"\n\nSelected by the pre-registered rule (highest in-sample net Sharpe): "
          f"entry {best['entry']:.1f}, exit {best['exit']:.1f}, "
          f"window {int(best['window'])}.\n"
          f"PSR {p:.3f}, Deflated Sharpe {dsr:.3f} against {n_trials} trials.\n",
        encoding="utf-8",
    )

    fx.save(build_sensitivity_figure(grid), "phase2_sensitivity")

    frozen = (
        f"entry={best['entry']:.1f} exit={best['exit']:.1f} "
        f"window={int(best['window'])} cost_bps={COST_BPS:.0f}"
    )
    registry.log_event(
        "is_freeze",
        f"{frozen} | selected by highest IS net Sharpe from {n_trials} declared "
        f"trials | IS net Sharpe {best['sharpe_net']:+.4f}, median across grid "
        f"{med:+.4f}, DSR {dsr:.4f} | hedge ratio beta={hr.beta:.6f} fitted "
        f"{hr.fit_start}..{hr.fit_end}",
    )
    logger.info("FROZEN: %s", frozen)
    logger.info("The out-of-sample period has still not been touched.")


if __name__ == "__main__":
    setup_logging()
    main()
