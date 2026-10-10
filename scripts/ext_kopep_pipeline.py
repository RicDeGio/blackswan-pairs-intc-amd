"""The full pipeline on KO/PEP, run past a gate that said no.

Run::

    python scripts/ext_kopep_pipeline.py

Produces ``outputs/figures/ext_kopep_pipeline.*`` and
``outputs/tables/ext_kopep_pipeline.md``.

Notes
-----
**The 15:30 gate failed and this was run anyway, at the user's direction.**
ADF p came in at 0.2108 against a required 0.05, and the half-life at 380 days
against a required 252. Under the rule as written the diagnostic was the
result. The 15:45 amendment records the override and restates the purpose.

What this now tests is **my own gate**, not the market. I asserted that a
spread with those numbers is not tradeable. If that assertion is sound KO/PEP
should fail out-of-sample despite looking 14x to 37x healthier than INTC/AMD
on every descriptive measure. If it succeeds, the gate was miscalibrated,
which is a finding about the method and worth more than another confirmation.

**This is not a hunt for a pair that works.** INTC/AMD remains the study. Any
profitable result here was obtained past a closed gate by someone who had
already seen the diagnostic, and is labelled that way wherever it appears.

Discipline is unchanged: the same eighteen configurations, the same selection
rule, the same split and costs, its own out-of-sample lock, its own freeze and
its own unlock event. The INTC/AMD Deflated Sharpe still discounts 18 trials;
KO/PEP gets its own, discounting its own 18.
"""
from __future__ import annotations

import itertools
import logging
import sys
from pathlib import Path

import pandas as pd
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, registry, spread  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402
from bsq.metrics import deflated_sharpe, psr  # noqa: E402

logger = logging.getLogger(__name__)

CONTROL = ("KO", "PEP")
MATCHED_START = "1980-03-17"
COST_BPS = 5.0
GRID = list(itertools.product((1.5, 2.0, 2.5), (0.0, 0.5), (60, 120, 250)))

#: What the study pair produced, for side-by-side reporting.
STUDY = {"is_sharpe": 0.1402, "oos_sharpe": -0.0175}

#: Control-pair colours, kept distinct from INTC blue and AMD orange.
GREEN = "#1baf7a"


def run_grid(px: pd.DataFrame, hr: spread.HedgeRatio) -> pd.DataFrame:
    """Evaluate the eighteen declared configurations in-sample.

    Parameters
    ----------
    px
        In-sample price frame for the control pair.
    hr
        Hedge ratio fitted on that frame.

    Returns
    -------
    pd.DataFrame
        One row per configuration, best first.
    """
    rows = []
    for entry, exit_, window in GRID:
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
            phase="6", sample="IS_KOPEP",
            params={"entry_z": entry, "exit_z": exit_, "window": window,
                    "cost_bps": COST_BPS},
            metrics=metrics,
            note="KO/PEP control pipeline, run past a closed gate at user direction",
        )
        rows.append({
            "entry": entry, "exit": exit_, "window": window,
            "sharpe_net": metrics["sharpe_net"], "cagr": float(s["CAGR"]),
            "max_dd": metrics["max_dd"], "n_trades": cfg.n_trades,
            "time_in_mkt": cfg.time_in_market,
            "ann_turnover": float(cfg.result.ann_turnover),
        })
    return pd.DataFrame(rows).sort_values("sharpe_net", ascending=False).reset_index(
        drop=True
    )


def build_figure(
    grid: pd.DataFrame,
    is_cfg: spread.ConfigResult,
    oos_cfg: spread.ConfigResult,
) -> go.Figure:
    """Build the control-pipeline exhibit.

    Parameters
    ----------
    grid
        The eighteen in-sample results.
    is_cfg, oos_cfg
        The frozen configuration on each period.

    Returns
    -------
    go.Figure
        Equity rebased to 1 at the start of each period, and the in-sample
        grid as a strip so the spread of outcomes is visible beside the one
        that was picked.
    """
    eq_is = (1 + is_cfg.result.returns).cumprod()
    eq_oos = (1 + oos_cfg.result.returns).cumprod()

    fig = make_subplots(
        rows=2, cols=1, vertical_spacing=0.18, row_heights=[0.62, 0.38],
        subplot_titles=(
            "KO/PEP, the frozen configuration, rebased to 1 at the start of each period",
            "All eighteen in-sample results. The circled one is what the rule selected",
        ),
    )

    for eq, colour, name in (
        (eq_is, fx.INK_2, "in-sample"),
        (eq_oos, fx.CRITICAL, "out-of-sample"),
    ):
        fig.add_trace(
            go.Scatter(
                x=eq.index, y=eq, name=name, mode="lines",
                line={"color": colour, "width": 2},
                hovertemplate=f"{name} %{{y:.2f}}<extra></extra>",
            ),
            row=1, col=1,
        )
    fig.add_hline(y=1.0, row=1, col=1, line={"color": fx.BASELINE, "width": 1})
    fig.add_vline(
        x=pd.Timestamp(pairs.SPLIT_DATE), row=1, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dash"},
        annotation_text="out-of-sample begins", annotation_position="top left",
        annotation_font={"color": fx.MUTED, "size": 11},
    )

    fig.add_trace(
        go.Scatter(
            x=grid["sharpe_net"], y=[0] * len(grid), mode="markers",
            showlegend=False,
            marker={"size": 11, "color": GREEN, "opacity": 0.7,
                    "line": {"width": 1, "color": fx.SURFACE}},
            hovertemplate="entry %{customdata[0]}, exit %{customdata[1]}, "
                          "window %{customdata[2]}<br>Sharpe %{x:+.3f}<extra></extra>",
            customdata=grid[["entry", "exit", "window"]].to_numpy(),
        ),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=[grid["sharpe_net"].iloc[0]], y=[0], mode="markers", showlegend=False,
            marker={"symbol": "circle-open", "size": 22,
                    "line": {"width": 2.5, "color": fx.INK}},
            hoverinfo="skip",
        ),
        row=2, col=1,
    )
    fig.add_vline(
        x=float(grid["sharpe_net"].median()), row=2, col=1,
        line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        annotation_text=f"median of all 18: {grid['sharpe_net'].median():+.3f}",
        annotation_position="bottom", annotation_font={"color": fx.MUTED, "size": 11},
    )

    fx.style(
        fig,
        "KO/PEP through the full pipeline, past a gate that said no",
        "The 15:30 gate required ADF p &lt; 0.05 and half-life &lt; 252 days. It got "
        "0.2108 and 380 days.<br>Run anyway to test whether that gate's own logic "
        "was right.",
        height=760,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 140, "b": 60})
    fig.update_yaxes(title_text="equity", row=1, col=1)
    fig.update_yaxes(visible=False, row=2, col=1)
    fig.update_xaxes(title_text="in-sample net Sharpe", row=2, col=1)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Run the eighteen, freeze, unlock the control's own period, run once."""
    a, b = CONTROL
    px_all = pairs.load_pair(CONTROL)
    px_all = px_all.loc[px_all.index >= pd.Timestamp(MATCHED_START)]
    px_is = pairs.in_sample(px_all)

    hr = spread.fit_hedge_ratio(px_is, log_prices=True)
    logger.info("hedge ratio: %s", hr)

    before = registry.trial_count(sample="IS_KOPEP")
    assert before == 0, (
        f"registry already holds {before} KO/PEP trials; delete them or the "
        "declared grid is no longer the first thing logged for this study"
    )

    grid = run_grid(px_is, hr)
    assert registry.trial_count(sample="IS_KOPEP") == 18

    logger.info("--- all eighteen, in-sample, best first ---")
    logger.info("\n%s", grid.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    med = float(grid["sharpe_net"].median())
    logger.info(
        "median %+.4f, best %+.4f, worst %+.4f, %d of 18 positive",
        med, grid["sharpe_net"].max(), grid["sharpe_net"].min(),
        int((grid["sharpe_net"] > 0).sum()),
    )

    best = grid.iloc[0]
    entry, exit_, window = float(best["entry"]), float(best["exit"]), int(best["window"])
    is_cfg = spread.run_config(px_is, hr, entry, exit_, window, cost_bps=COST_BPS)
    is_sharpe = float(is_cfg.result.summary()["Sharpe"])

    frozen = f"entry={entry} exit={exit_} window={window} cost_bps={COST_BPS:.0f}"
    registry.log_event(
        "is_freeze_kopep",
        f"{frozen} | KO/PEP control, selected by highest IS net Sharpe from its own "
        f"18 declared trials | IS net Sharpe {is_sharpe:+.4f}, median {med:+.4f} | "
        f"beta={hr.beta:.6f} fitted {hr.fit_start}..{hr.fit_end}",
    )
    logger.info("FROZEN (control): %s, in-sample %+.4f", frozen, is_sharpe)

    pairs.out_of_sample(
        px_all, unlock=True, study="kopep",
        reason=(
            f"KO/PEP control pipeline. Its own 18 trials are logged and its own "
            f"configuration frozen ({frozen}, beta {hr.beta:.6f}). Run past the "
            f"15:30 gate, which failed on both conditions, at the user's direction "
            f"and recorded as an override in the 15:45 amendment. Separate from the "
            f"INTC/AMD out-of-sample period, whose access count is unaffected."
        ),
    )

    oos_cfg = spread.run_config_on_slice(
        px_all, hr, entry, exit_, window,
        start=pairs.SPLIT_DATE, cost_bps=COST_BPS,
    )
    s_oos = oos_cfg.result.summary()
    oos_sharpe = float(s_oos["Sharpe"])

    registry.log_trial(
        phase="6", sample="OOS_KOPEP",
        params={"entry_z": entry, "exit_z": exit_, "window": window,
                "cost_bps": COST_BPS},
        metrics={
            "sharpe_net": oos_sharpe,
            "sharpe_gross": float(oos_cfg.result.gross_sharpe),
            "total_return": float(s_oos["Total return"]),
            "max_dd": float(s_oos["Max drawdown"]),
            "n_trades": oos_cfg.n_trades,
        },
        note="KO/PEP control confirmation run; not a selection trial",
    )

    s_is = is_cfg.result.summary()
    table = pd.DataFrame([
        {
            "pair": "KO/PEP (control)", "period": "in-sample",
            "sharpe_net": is_sharpe, "sharpe_gross": float(is_cfg.result.gross_sharpe),
            "cagr": float(s_is["CAGR"]), "total_return": float(s_is["Total return"]),
            "max_dd": float(s_is["Max drawdown"]), "n_trades": is_cfg.n_trades,
            "ann_turnover": float(is_cfg.result.ann_turnover),
        },
        {
            "pair": "KO/PEP (control)", "period": "out-of-sample",
            "sharpe_net": oos_sharpe, "sharpe_gross": float(oos_cfg.result.gross_sharpe),
            "cagr": float(s_oos["CAGR"]), "total_return": float(s_oos["Total return"]),
            "max_dd": float(s_oos["Max drawdown"]), "n_trades": oos_cfg.n_trades,
            "ann_turnover": float(oos_cfg.result.ann_turnover),
        },
    ])

    dsr = deflated_sharpe(oos_cfg.result.returns, n_trials=18)
    logger.info("=== KO/PEP control: in-sample vs out-of-sample ===")
    logger.info("\n%s", table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    logger.info(
        "PSR %.4f, Deflated Sharpe against its own 18 trials %.4f",
        psr(oos_cfg.result.returns, sr_benchmark=0.0), dsr,
    )
    logger.info(
        "study pair for comparison: INTC/AMD in-sample %+.4f, out-of-sample %+.4f",
        STUDY["is_sharpe"], STUDY["oos_sharpe"],
    )

    logger.info("=== the prediction written at 15:45 ===")
    parts = {
        "in-sample above +0.1402": is_sharpe > STUDY["is_sharpe"],
        "out-of-sample below +0.5": oos_sharpe < 0.5,
    }
    for claim, held in parts.items():
        logger.info("  %-28s %s", claim, "HELD" if held else "FAILED")
    n_held = sum(parts.values())
    logger.info("  -> %d of 2 held", n_held)

    if oos_sharpe >= 0.5:
        logger.warning(
            "KO/PEP cleared +0.5 out-of-sample. The 15:45 amendment committed me to "
            "concluding that the half-life criterion in my gate was badly calibrated. "
            "That is the finding, and it belongs in the writeup as a correction to my "
            "own method."
        )
    else:
        logger.info(
            "The gate's logic holds: a 380-day half-life is not harvestable by a "
            "60-to-250-day z-score, even on a pair that looks 14x to 37x healthier "
            "than the study pair on every descriptive measure. Refusing to backtest "
            "it was the right call, and running it anyway confirmed rather than "
            "overturned that."
        )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    grid.to_csv(TABLE_DIR / "ext_kopep_grid.csv", index=False)
    table.to_csv(TABLE_DIR / "ext_kopep_pipeline.csv", index=False)
    (TABLE_DIR / "ext_kopep_pipeline.md").write_text(
        "# KO/PEP through the full pipeline, past a gate that said no\n\n"
        "**The 15:30 gate failed on both conditions** — ADF p 0.2108 against a required "
        "0.05, half-life 380 days against a required 252 — **and this was run anyway, "
        "at the user's direction.** The 15:45 amendment records the override. What it "
        "tests is my own gate: I asserted a spread with those numbers is not tradeable, "
        "and this checks whether that assertion was right.\n\n"
        "**Not a hunt for a pair that works.** INTC/AMD remains the study. Anything "
        "here was obtained past a closed gate by someone who had already seen the "
        "diagnostic.\n\n"
        + table.round(4).to_markdown(index=False)
        + f"\n\nINTC/AMD for comparison: in-sample {STUDY['is_sharpe']:+.4f}, "
          f"out-of-sample {STUDY['oos_sharpe']:+.4f}.\n\n"
          f"Deflated Sharpe against KO/PEP's own 18 trials: {dsr:.4f}.\n\n"
          "## The prediction written at 15:45\n\n"
          "| Claim | Outcome |\n|---|---|\n"
          f"| in-sample above +0.1402 | "
          f"{'HELD' if parts['in-sample above +0.1402'] else 'FAILED'} "
          f"({is_sharpe:+.4f}) |\n"
          f"| out-of-sample below +0.5 | "
          f"{'HELD' if parts['out-of-sample below +0.5'] else 'FAILED'} "
          f"({oos_sharpe:+.4f}) |\n\n"
        + (
            "**The gate's logic holds.** A 380-day half-life is not harvestable by a "
            "60-to-250-day z-score: the signal enters and exits several times inside a "
            "single reversion, and costs take what is left. Refusing to backtest on "
            "that basis was the right call, and overriding it confirmed the call "
            "rather than overturning it.\n"
            if oos_sharpe < 0.5 else
            "**The gate was miscalibrated.** KO/PEP cleared +0.5 out-of-sample despite "
            "failing the half-life criterion, so that criterion was wrong as written. "
            "This is a correction to my own method, not a strategy result.\n"
        )
        + "\n## All eighteen, in-sample\n\n"
        + grid.round(4).to_markdown(index=False)
        + "\n\n## Trial accounting\n\n"
          "These 18 are KO/PEP's own and are logged under `IS_KOPEP`. The INTC/AMD "
          "Deflated Sharpe still discounts **18**, not 36: a different pair is a "
          "different hypothesis, and nothing here could have been selected as the "
          "INTC/AMD result, which was frozen at 10:17:50. The control has its own "
          "lock, its own freeze (`is_freeze_kopep`) and its own unlock "
          "(`oos_unlock_kopep`), so the study's access count stays at three.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(grid, is_cfg, oos_cfg), "ext_kopep_pipeline")
    logger.info("KO/PEP full pipeline complete")


if __name__ == "__main__":
    setup_logging()
    main()
