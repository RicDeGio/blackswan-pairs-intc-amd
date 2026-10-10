"""The out-of-sample run. One configuration, once.

Run::

    python scripts/phase2_oos.py

This is the irreversible step. It unlocks the withheld period, which appends a
timestamped ``oos_unlock`` row to the experiment registry, and runs the single
configuration frozen at the end of Phase 2b. Whatever comes out goes in the
report.

Notes
-----
Nothing is chosen here. Every number the run depends on was fixed before the
unlock and is hardcoded below rather than recomputed from a selection:

- the hedge ratio, estimated on in-sample data only;
- the entry, exit and window, selected by the pre-registered rule from the
  eighteen declared configurations;
- the transaction cost and the one-day execution lag.

The script asserts that the in-sample hedge ratio still reproduces the frozen
value before it unlocks anything, so a code change that silently moved beta
would stop the run rather than quietly re-define the test.

The z-score is warmed up on the last 60 in-sample days, and a position open on
2014-12-31 carries into 2015. Both are what a trader standing at the split
would actually have had.
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, registry, spread  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402
from bsq.metrics import deflated_sharpe, psr, sharpe  # noqa: E402

logger = logging.getLogger(__name__)

# Frozen at 10:17:50 by scripts/phase2_grid.py. See the is_freeze event.
FROZEN_ENTRY = 1.5
FROZEN_EXIT = 0.5
FROZEN_WINDOW = 60
COST_BPS = 5.0
FROZEN_BETA = 0.693889
FROZEN_IS_SHARPE = 0.1402


def build_figure(
    is_cfg: spread.ConfigResult,
    oos_cfg: spread.ConfigResult,
    split: date,
) -> go.Figure:
    """Build the in-sample / out-of-sample exhibit.

    Parameters
    ----------
    is_cfg, oos_cfg
        The same configuration run on each period.
    split
        First day of the out-of-sample period.

    Returns
    -------
    go.Figure
        Equity on top, drawdown below, with the split marked. Equity is
        rebased to 1 at the start of each period so the two are comparable
        rather than one being a continuation of the other's level.
    """
    eq_is = (1 + is_cfg.result.returns).cumprod()
    eq_oos = (1 + oos_cfg.result.returns).cumprod()

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.10,
        row_heights=[0.62, 0.38],
        subplot_titles=(
            "Equity of the frozen configuration, rebased to 1 at the start of each period",
            "Drawdown",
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
        dd = eq / eq.cummax() - 1
        fig.add_trace(
            go.Scatter(
                x=dd.index, y=dd, name=name, mode="lines", showlegend=False,
                line={"color": colour, "width": 2},
                hovertemplate=f"{name} %{{y:.1%}}<extra></extra>",
            ),
            row=2, col=1,
        )

    fig.add_hline(y=1.0, row=1, col=1, line={"color": fx.BASELINE, "width": 1})
    for row in (1, 2):
        fig.add_vline(
            x=pd.Timestamp(split), row=row, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dash"},
        )
    fig.add_annotation(
        x=pd.Timestamp(split), y=eq_is.max(), row=1, col=1,
        text="split: out-of-sample begins", showarrow=False,
        xanchor="left", xshift=8, font={"color": fx.MUTED, "size": 11},
    )

    fx.style(
        fig,
        "Thirty-five years in, eleven years out, one configuration",
        f"Entry {FROZEN_ENTRY}, exit {FROZEN_EXIT}, {FROZEN_WINDOW}-day window, "
        f"beta {FROZEN_BETA:.4f} fitted in-sample and held fixed. "
        f"Net of {COST_BPS:.0f} bps one-way.",
        height=720,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 128, "b": 56})
    fig.update_yaxes(tickformat=".0%", row=2, col=1)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Unlock, run once, report."""
    px_all = pairs.load_pair()
    px_is = pairs.in_sample(px_all)

    hr = spread.fit_hedge_ratio(px_is, log_prices=True)
    logger.info("hedge ratio: %s", hr)
    assert abs(hr.beta - FROZEN_BETA) < 1e-6, (
        f"beta moved since the freeze: {hr.beta:.6f} vs {FROZEN_BETA:.6f}"
    )
    assert hr.fit_end.isoformat() == "2014-12-31", "hedge ratio fitted past the split"

    is_cfg = spread.run_config(
        px_is, hr, FROZEN_ENTRY, FROZEN_EXIT, FROZEN_WINDOW, cost_bps=COST_BPS
    )
    is_sharpe = float(is_cfg.result.summary()["Sharpe"])
    assert abs(is_sharpe - FROZEN_IS_SHARPE) < 1e-3, (
        f"in-sample result moved since the freeze: {is_sharpe:.4f}"
    )
    logger.info("in-sample reproduces the frozen result: %+.4f", is_sharpe)

    prior_unlocks = len(registry.events(kind="oos_unlock"))
    logger.info("out-of-sample unlocks before this run: %d", prior_unlocks)

    if prior_unlocks:
        reason = (
            f"RE-RUN #{prior_unlocks + 1}, no parameter changed. Regenerating the "
            f"report with the same frozen configuration (entry={FROZEN_ENTRY} "
            f"exit={FROZEN_EXIT} window={FROZEN_WINDOW} beta={FROZEN_BETA:.6f}). "
            f"The out-of-sample period was first seen at the unlock above; a "
            f"re-run cannot un-see it, and is recorded rather than suppressed."
        )
    else:
        reason = (
            f"Phase 2b froze entry={FROZEN_ENTRY} exit={FROZEN_EXIT} "
            f"window={FROZEN_WINDOW} cost_bps={COST_BPS:.0f} with beta="
            f"{FROZEN_BETA:.6f} at 10:17:50, selected by the pre-registered rule "
            f"from all 18 declared trials. Phases 3 and 5 are complete and "
            f"condition (3) already failed at p=0.708. Running the frozen "
            f"configuration once on 2015-01-01 onwards."
        )
    pairs.out_of_sample(px_all, unlock=True, reason=reason)

    oos_cfg = spread.run_config_on_slice(
        px_all, hr, FROZEN_ENTRY, FROZEN_EXIT, FROZEN_WINDOW,
        start=pairs.SPLIT_DATE, cost_bps=COST_BPS,
    )
    s_oos = oos_cfg.result.summary()
    oos_sharpe = float(s_oos["Sharpe"])

    if prior_unlocks:
        logger.warning(
            "this is access #%d to the out-of-sample period; the result is "
            "unchanged and no OOS trial is logged for a re-run",
            prior_unlocks + 1,
        )
    else:
        registry.log_trial(
            phase="2", sample="OOS",
            params={
                "entry_z": FROZEN_ENTRY, "exit_z": FROZEN_EXIT,
                "window": FROZEN_WINDOW, "cost_bps": COST_BPS,
            },
            metrics={
                "sharpe_net": oos_sharpe,
                "sharpe_gross": float(oos_cfg.result.gross_sharpe),
                "total_return": float(s_oos["Total return"]),
                "max_dd": float(s_oos["Max drawdown"]),
                "n_trades": oos_cfg.n_trades,
            },
            note=(
                "confirmation run of the frozen configuration; not a selection "
                "trial, the Deflated Sharpe still discounts the 18 in-sample trials"
            ),
        )

    s_is = is_cfg.result.summary()
    rows = []
    for name, cfg, s in (("in-sample", is_cfg, s_is), ("out-of-sample", oos_cfg, s_oos)):
        rows.append({
            "period": name,
            "from": cfg.result.returns.index[0].date(),
            "to": cfg.result.returns.index[-1].date(),
            "days": len(cfg.result.returns),
            "sharpe_net": float(s["Sharpe"]),
            "sharpe_gross": float(cfg.result.gross_sharpe),
            "cagr": float(s["CAGR"]),
            "total_return": float(s["Total return"]),
            "max_dd": float(s["Max drawdown"]),
            "hit_rate": float(s["Hit rate"]),
            "n_trades": cfg.n_trades,
            "time_in_mkt": cfg.time_in_market,
            "ann_turnover": float(cfg.result.ann_turnover),
        })
    table = pd.DataFrame(rows).set_index("period")

    logger.info("=== IN-SAMPLE vs OUT-OF-SAMPLE, the frozen configuration ===")
    logger.info("\n%s", table.T.to_string(float_format=lambda v: f"{v:.4f}"))

    n_trials = registry.trial_count(phase="2", sample="IS")
    dsr = deflated_sharpe(oos_cfg.result.returns, n_trials=n_trials)
    logger.info("--- deflation of the out-of-sample result ---")
    logger.info("PSR (vs 0): %.4f", psr(oos_cfg.result.returns, sr_benchmark=0.0))
    logger.info("Deflated Sharpe against %d in-sample trials: %.4f", n_trials, dsr)

    logger.info("=== PRE-REGISTERED CONDITION (1): OOS net Sharpe > 0.5 ===")
    met = oos_sharpe > 0.5
    logger.info("OOS net Sharpe %+.4f  ->  condition (1) %s", oos_sharpe, "MET" if met else "NOT MET")
    logger.info(
        "the prediction written at 09:30, before any data was loaded, was that "
        "this condition would fail: %s", "correct" if not met else "WRONG"
    )

    decay = oos_sharpe - is_sharpe
    logger.info(
        "Sharpe decay from in-sample to out-of-sample: %+.4f (%.4f -> %.4f)",
        decay, is_sharpe, oos_sharpe,
    )

    # The aggregate in-sample number hides when it was earned. The equity curve
    # makes it obvious; the decade split puts a figure on it.
    joined = pd.concat([is_cfg.result.returns, oos_cfg.result.returns])
    by_decade = []
    for dec, chunk in joined.groupby((joined.index.year // 10) * 10):
        by_decade.append({
            "decade": f"{dec}s",
            "sharpe": float(sharpe(chunk)),
            "total_return": float((1 + chunk).prod() - 1),
            "days": len(chunk),
        })
    decades = pd.DataFrame(by_decade).set_index("decade")

    pre, post = (
        is_cfg.result.returns[is_cfg.result.returns.index.year < 1990],
        is_cfg.result.returns[is_cfg.result.returns.index.year >= 1990],
    )
    logger.info("=== when was the in-sample edge actually earned? ===")
    logger.info("\n%s", decades.to_string(float_format=lambda v: f"{v:.3f}"))
    logger.info(
        "in-sample 1980-1989: Sharpe %+.3f, total return %+.1f%%, %d days",
        sharpe(pre), 100 * ((1 + pre).prod() - 1), len(pre),
    )
    logger.info(
        "in-sample 1990-2014: Sharpe %+.3f, total return %+.1f%%, %d days",
        sharpe(post), 100 * ((1 + post).prod() - 1), len(post),
    )
    logger.info(
        "-> the entire positive in-sample Sharpe is one decade. The signal had "
        "already failed for 25 years INSIDE the training period, and a single "
        "in-sample/out-of-sample split cannot show that."
    )
    logger.info(
        "   An earlier version of this script asserted that a walk-forward would "
        "have rejected the signal in 1995. That was a guess, and running it "
        "(scripts/ext_walkforward.py) refuted it: a walk-forward re-fits beta and "
        "re-picks the configuration every year, so it adapts rather than dying, and "
        "its trailing 5-year Sharpe only turns negative for good in 2025. What it "
        "does show is that the adaptation never helps - see the extension."
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLE_DIR / "phase2_oos.csv")
    (TABLE_DIR / "phase2_oos.md").write_text(
        "# The out-of-sample run\n\n"
        f"One configuration, run once: entry {FROZEN_ENTRY}, exit {FROZEN_EXIT}, "
        f"window {FROZEN_WINDOW}, {COST_BPS:.0f} bps one-way, beta "
        f"{FROZEN_BETA:.6f} fitted on in-sample data and held fixed.\n\n"
        + table.T.round(4).to_markdown()
        + f"\n\nPre-registered condition (1), out-of-sample net Sharpe > 0.5: "
          f"**{'MET' if met else 'NOT MET'}** ({oos_sharpe:+.4f}).\n\n"
          f"Sharpe decay {decay:+.4f}. Deflated Sharpe against the {n_trials} "
          f"in-sample trials: {dsr:.4f}.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(is_cfg, oos_cfg, pairs.SPLIT_DATE), "phase2_oos")

    unlocks = registry.events(kind="oos_unlock")
    logger.info("--- registry ---")
    logger.info("out-of-sample unlocks: %d", len(unlocks))
    for e in unlocks:
        logger.info("  %s", e[1])
    logger.info(
        "in-sample selection trials: %d; out-of-sample confirmation runs: %d",
        registry.trial_count(phase="2", sample="IS"),
        registry.trial_count(phase="2", sample="OOS"),
    )
    # What matters is not that the period was touched once, but that the first
    # touch came after the configuration was frozen. Re-runs that change no
    # parameter cannot undo that, and are disclosed rather than suppressed.
    freezes = registry.events(kind="is_freeze")
    assert freezes, "no is_freeze event: the configuration was never frozen"
    assert unlocks[0][1] > freezes[0][1], (
        f"first unlock {unlocks[0][1]} precedes the freeze {freezes[0][1]}"
    )
    if len(unlocks) > 1:
        logger.warning(
            "the out-of-sample period has been accessed %d times. First access "
            "%s, after the freeze at %s. Later accesses re-ran the identical "
            "frozen configuration. This belongs in the writeup.",
            len(unlocks), unlocks[0][1], freezes[0][1],
        )
    assert np.isfinite(oos_sharpe), "out-of-sample Sharpe is not finite"


if __name__ == "__main__":
    setup_logging()
    main()
