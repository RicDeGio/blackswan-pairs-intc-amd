"""Why did KO/PEP collapse out-of-sample: broken relationship, or slow one?

Run::

    python scripts/ext_kopep_diagnosis.py

Produces ``outputs/figures/ext_kopep_diagnosis.*`` and
``outputs/tables/ext_kopep_diagnosis.md``.

Notes
-----
KO/PEP went from +0.6901 in-sample to -0.4263 out-of-sample. Three stories fit
that and they carry different lessons:

(a) the cointegration broke, so the failure is about KO and PEP;
(b) the relationship held but reverts more slowly than the signal can wait,
    so the failure is about signal design and generalises;
(c) the in-sample result was never real, because a mean-reverting spread
    makes money in-sample close to by construction when the level it reverts
    to is estimated from that same sample.

The thresholds that separate them were fixed in the ``PREREGISTRATION.md``
amendment of 15:55, before any of this was computed. Everything here uses the
**in-sample beta unchanged**, so the numbers are like-for-like with Phase 2a.

No trials: these are descriptive statistics of a spread whose parameters were
frozen hours ago.
"""
from __future__ import annotations

import logging
import math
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

logger = logging.getLogger(__name__)

CONTROL = ("KO", "PEP")
MATCHED_START = "1980-03-17"
COST_BPS = 5.0
FROZEN = {"entry": 2.0, "exit_": 0.5, "window": 60}

# The in-sample reference numbers these are judged against.
IS_ADF_P = 0.2108
IS_R2 = 0.9724
IS_BETA = 1.017045
IS_HALF_LIFE = 379.9

# Thresholds declared at 15:55.
BROKEN_ADF_P = 0.5
BROKEN_R2 = 0.80
BROKEN_BETA_DRIFT = 0.30
SLOW_HALF_LIFE_MULTIPLE = 2.0

ROLL_WINDOW = 500
ROLL_STEP = 10
GREEN = "#1baf7a"


def holding_periods(pos: pd.Series) -> pd.Series:
    """Length in trading days of each completed position.

    Parameters
    ----------
    pos
        Position series of -1, 0, +1.

    Returns
    -------
    pd.Series
        One entry per completed holding spell.

    Notes
    -----
    A spell runs from the first non-zero day to the last day before the
    position returns to zero or flips sign. Compared against the half-life,
    this says whether the signal is giving the spread time to revert.
    """
    spells, run = [], 0
    prev = 0.0
    for v in pos.to_numpy():
        if v != 0 and v == prev:
            run += 1
        elif v != 0:
            if run:
                spells.append(run)
            run = 1
        else:
            if run:
                spells.append(run)
            run = 0
        prev = v
    if run:
        spells.append(run)
    return pd.Series(spells, dtype=float)


def describe(px: pd.DataFrame, hr: spread.HedgeRatio, label: str) -> dict[str, float]:
    """Spread diagnostics on one period, using a fixed hedge ratio.

    Parameters
    ----------
    px
        Price frame for the period.
    hr
        The in-sample hedge ratio, held fixed.
    label
        Name for the log line.

    Returns
    -------
    dict
        ADF p, half-life, crossings per year, spread sd, and the R-squared and
        beta of a regression refitted on this period alone.
    """
    s = spread.build_spread(px, hr)
    adf = spread.adf_test(s)
    hl = spread.half_life(s)
    years = len(px) / TRADING_DAYS
    refit = spread.fit_hedge_ratio(px, log_prices=True)

    out = {
        "adf_p": adf["pvalue"],
        "half_life_days": hl,
        "crossings_per_year": spread.mean_crossings(s) / years,
        "spread_sd": float(s.std()),
        "refit_beta": refit.beta,
        "refit_r2": refit.r_squared,
        "years": years,
    }
    logger.info(
        "%-14s ADF p %.4f | half-life %7s | %.1f crossings/yr | refit beta %.4f, "
        "R2 %.4f | spread sd %.4f",
        label, out["adf_p"],
        f"{hl:.0f}d" if np.isfinite(hl) else "infinite",
        out["crossings_per_year"], out["refit_beta"], out["refit_r2"], out["spread_sd"],
    )
    return out


def build_figure(
    rolling: pd.DataFrame,
    is_d: dict[str, float],
    oos_d: dict[str, float],
) -> go.Figure:
    """Build the diagnosis exhibit.

    Parameters
    ----------
    rolling
        Rolling half-life, ADF p and R-squared over the whole span.
    is_d, oos_d
        The two period summaries.

    Returns
    -------
    go.Figure
        Rolling half-life against the holding period the signal allows,
        rolling R-squared, and rolling ADF p.
    """
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.09,
        row_heights=[0.40, 0.28, 0.32],
        subplot_titles=(
            "Rolling half-life, log scale. The spikes are windows where the fitted "
            "process is not mean-reverting at all",
            "Rolling R-squared - is the relationship still there?",
            "Rolling ADF p-value - is the spread still stationary?",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=rolling.index, y=rolling["half_life"], name="half-life", mode="lines",
            showlegend=False, line={"color": GREEN, "width": 2},
            hovertemplate="half-life %{y:.0f}d<extra></extra>",
        ),
        row=1, col=1,
    )
    fig.add_hline(
        y=is_d["mean_hold"], row=1, col=1,
        line={"color": fx.CRITICAL, "width": 2, "dash": "dash"},
        annotation_text=f"the signal holds a position for {is_d['mean_hold']:.0f}d "
                        f"on average",
        annotation_position="bottom left",
        annotation_font={"color": fx.CRITICAL, "size": 11},
    )

    fig.add_trace(
        go.Scatter(
            x=rolling.index, y=rolling["r2"], name="R2", mode="lines",
            showlegend=False, line={"color": fx.INK_2, "width": 2},
            hovertemplate="R2 %{y:.3f}<extra></extra>",
        ),
        row=2, col=1,
    )
    fig.add_hline(
        y=BROKEN_R2, row=2, col=1,
        line={"color": fx.WARNING, "width": 1, "dash": "dot"},
        annotation_text=f"{BROKEN_R2:.2f}: the declared 'broken' line",
        annotation_position="bottom right",
        annotation_font={"color": fx.WARNING, "size": 11},
    )

    fig.add_trace(
        go.Scatter(
            x=rolling.index, y=rolling["adf_p"], name="ADF p", mode="lines",
            showlegend=False, line={"color": fx.INK_2, "width": 2},
            hovertemplate="ADF p %{y:.3f}<extra></extra>",
        ),
        row=3, col=1,
    )
    fig.add_hline(
        y=BROKEN_ADF_P, row=3, col=1,
        line={"color": fx.WARNING, "width": 1, "dash": "dot"},
        annotation_text=f"{BROKEN_ADF_P:.2f}: the declared 'broken' line",
        annotation_position="top right",
        annotation_font={"color": fx.WARNING, "size": 11},
    )

    for row in (1, 2, 3):
        fig.add_vline(
            x=pd.Timestamp(pairs.SPLIT_DATE), row=row, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dash"},
        )
    fig.add_annotation(
        x=pd.Timestamp(pairs.SPLIT_DATE), y=1.0, yref=fx.axis_ref(2, "y"),
        text="out-of-sample begins", showarrow=False,
        xanchor="left", xshift=6, font={"color": fx.MUTED, "size": 11},
    )

    fx.style(
        fig,
        "KO/PEP: the legs kept moving together, the level stopped standing still",
        f"{ROLL_WINDOW}-day rolling windows, log scale on the half-life. Local "
        f"reversion slowed modestly ({is_d['local_half_life']:.0f} to "
        f"{oos_d['local_half_life']:.0f} days); the long-run anchoring went away "
        f"({is_d['net_drift_sd_per_year']:+.3f} to "
        f"{oos_d['net_drift_sd_per_year']:+.3f} sd of level drift per year).",
        height=900,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 132, "b": 56})
    # Log scale: the series sits around 20-60 days with occasional excursions to
    # the 3,000-day cap, and on a linear axis the cap is all you can see.
    # Explicit range, in log10 units. Autorange on a log axis with an hline
    # annotation blows the top out and crushes the series into the floor.
    fig.update_yaxes(
        title_text="days", type="log", row=1, col=1,
        range=[math.log10(8), math.log10(4000)],
        tickvals=[10, 30, 100, 300, 1000, 3000],
        ticktext=["10", "30", "100", "300", "1,000", "3,000+"],
    )
    fig.update_yaxes(range=[0, 1.02], row=2, col=1)
    fig.update_yaxes(range=[0, 1.02], row=3, col=1)
    for ann in fig.layout.annotations[:3]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Decide between a broken relationship and a slower one."""
    px_all = pairs.load_pair(CONTROL)
    px_all = px_all.loc[px_all.index >= pd.Timestamp(MATCHED_START)]
    px_is = pairs.in_sample(px_all)
    px_oos = px_all.loc[px_all.index.date >= pairs.SPLIT_DATE]

    hr = spread.fit_hedge_ratio(px_is, log_prices=True)
    assert abs(hr.beta - IS_BETA) < 1e-5, "the in-sample hedge ratio moved"

    logger.info("=== same spread, same beta, two periods ===")
    is_d = describe(px_is, hr, "in-sample")
    oos_d = describe(px_oos, hr, "out-of-sample")

    # How long does the signal actually give the spread to revert?
    for period, px_, d in (("in-sample", px_is, is_d), ("out-of-sample", px_oos, oos_d)):
        s = spread.build_spread(px_all, hr)
        z = spread.zscore(s, FROZEN["window"])
        pos = spread.positions(z, FROZEN["entry"], FROZEN["exit_"]).loc[px_.index]
        spells = holding_periods(pos)
        d["mean_hold"] = float(spells.mean()) if len(spells) else float("nan")
        d["n_spells"] = int(len(spells))
        # Measured on 250-day windows, not on the whole period. These are
        # different quantities and conflating them is what made the declared
        # discriminator ambiguous; see the local-vs-long-run block below.
        chunk = spread.build_spread(px_, hr)
        local = [
            spread.half_life(chunk.iloc[i : i + 250])
            for i in range(0, len(chunk) - 250, 50)
        ]
        d["local_half_life"] = float(np.median([h for h in local if np.isfinite(h)]))
        logger.info(
            "%-14s mean holding period %.0f days over %d spells, against a LOCAL "
            "half-life of %.0f days -> the signal waits %.0f%% of one local reversion",
            period, d["mean_hold"], d["n_spells"], d["local_half_life"],
            100 * d["mean_hold"] / d["local_half_life"],
        )

    # --- the thing the discriminator could not see ------------------------
    # "Half-life" was doing two jobs in the 15:55 amendment. Measured on short
    # windows it describes how fast the spread returns to where it has
    # recently been; measured on the whole period it describes whether it
    # returns to a fixed long-run level. Those gave opposite answers here, so
    # both are reported and the drift of the level itself is measured
    # directly, which is what actually decides the question.
    logger.info("=== local reversion against long-run anchoring ===")
    for period, d in (("in-sample", is_d), ("out-of-sample", oos_d)):
        logger.info(
            "%-14s local half-life %3.0fd (250-day windows) | whole-period half-life "
            "%s", period, d["local_half_life"],
            f"{d['half_life_days']:.0f}d" if np.isfinite(d["half_life_days"])
            else "infinite",
        )

    for period, x, d in (
        ("in-sample", spread.build_spread(px_is, hr), is_d),
        ("out-of-sample", spread.build_spread(px_oos, hr), oos_d),
    ):
        years = len(x) / TRADING_DAYS
        net = float(
            (x.iloc[-TRADING_DAYS:].mean() - x.iloc[:TRADING_DAYS].mean())
            / x.std() / years
        )
        d["net_drift_sd_per_year"] = net
        logger.info(
            "%-14s the LEVEL drifts %+.3f sd per year, net start to end",
            period, net,
        )
    logger.info(
        "-> in-sample the spread ended where it started (%.3f sd/yr, i.e. anchored); "
        "out-of-sample it walked away at %+.3f sd/yr. A strategy that fades "
        "deviations from a rolling mean makes money when the level stands still and "
        "loses when the level walks.",
        is_d["net_drift_sd_per_year"], oos_d["net_drift_sd_per_year"],
    )

    # --- the declared discriminator --------------------------------------
    beta_drift = abs(oos_d["refit_beta"] - IS_BETA) / IS_BETA
    broken = (
        oos_d["adf_p"] > BROKEN_ADF_P
        or oos_d["refit_r2"] < BROKEN_R2
        or beta_drift > BROKEN_BETA_DRIFT
    )
    slower = oos_d["half_life_days"] > SLOW_HALF_LIFE_MULTIPLE * IS_HALF_LIFE

    logger.info("=== the discriminator declared at 15:55 ===")
    logger.info(
        "  (a) relationship broke?  ADF p %.4f vs >%.2f | refit R2 %.4f vs <%.2f | "
        "beta drift %.1f%% vs >%.0f%%  -> %s",
        oos_d["adf_p"], BROKEN_ADF_P, oos_d["refit_r2"], BROKEN_R2,
        100 * beta_drift, 100 * BROKEN_BETA_DRIFT, "YES" if broken else "NO",
    )
    logger.info(
        "  (b) half-life lengthened?  %.0fd vs >%.0fd  -> %s",
        oos_d["half_life_days"], SLOW_HALF_LIFE_MULTIPLE * IS_HALF_LIFE,
        "YES" if slower else "NO",
    )

    # Neither pre-declared box fits, and forcing it into one would be worse
    # than saying so. Both effects are present; they are not the same size.
    local_slowdown = oos_d["local_half_life"] / is_d["local_half_life"]
    drift_total_sd = abs(oos_d["net_drift_sd_per_year"]) * oos_d["years"]

    verdict = (
        f"Both effects are present and they are not the same size. The local "
        f"reversion slowed by {100 * (local_slowdown - 1):.0f}% "
        f"({is_d['local_half_life']:.0f} to {oos_d['local_half_life']:.0f} days on "
        f"250-day windows), which is real but modest. The long-run anchoring did not "
        f"slow, it went away: the level drifted a net "
        f"{is_d['net_drift_sd_per_year']:+.3f} sd per year in-sample and "
        f"{oos_d['net_drift_sd_per_year']:+.3f} out-of-sample, and whole-period ADF p "
        f"moved from {IS_ADF_P:.2f} to {oos_d['adf_p']:.2f}. The second dominates, and "
        f"the magnitudes say why: over {oos_d['years']:.1f} years that drift carries "
        f"the level {drift_total_sd:.1f} sd, comparable to the "
        f"{FROZEN['entry']:.1f} sd entry threshold itself, so a strategy fading "
        f"deviations is systematically short the direction the level is travelling. "
        f"A 50% slower local clock does not turn +0.69 into -0.43; a level that walks "
        f"past your entry band does."
    )
    logger.info("  VERDICT: %s", verdict)
    logger.info(
        "  neither of the three boxes declared at 15:55 fits cleanly, and the right "
        "answer sits between (a) and (b). Forcing it into one would be worse than "
        "saying so. The discriminator was also ambiguous on its own terms: it said "
        "'half-life' without saying which, and the two give different answers - "
        "local lengthened 52%%, whole-period went to infinity."
    )
    logger.info(
        "  the drift measurement that settles it was added AFTER seeing that "
        "conflict, not declared at 15:55. Recorded as such."
    )
    logger.info(
        "prediction written at 15:55 was (b) with a component of (c): WRONG on both "
        "counts. The relationship's long-run anchoring broke, which is (a); and the "
        "in-sample performance is explained by that rather than being unreal, so no "
        "(c) component either."
    )

    # --- rolling view so the transition is visible ------------------------
    logger.info("computing rolling diagnostics...")
    s_all = spread.build_spread(px_all, hr)
    beta_roll = spread.rolling_hedge_ratio(px_all, ROLL_WINDOW, ROLL_STEP)
    adf_roll = spread.rolling_adf(s_all, ROLL_WINDOW, ROLL_STEP)
    hl_roll = []
    for end in range(ROLL_WINDOW, len(s_all) + 1, ROLL_STEP):
        hl = spread.half_life(s_all.iloc[end - ROLL_WINDOW : end])
        hl_roll.append(min(hl, 3000.0) if np.isfinite(hl) else 3000.0)
    rolling = pd.DataFrame(
        {"half_life": hl_roll, "adf_p": adf_roll["adf_p"].to_numpy(),
         "r2": beta_roll["r_squared"].to_numpy()},
        index=adf_roll.index,
    )
    pre = rolling.loc[rolling.index.date < pairs.SPLIT_DATE, "half_life"].median()
    post = rolling.loc[rolling.index.date >= pairs.SPLIT_DATE, "half_life"].median()
    logger.info(
        "median rolling half-life: %.0f days before the split, %.0f days after "
        "(%.1fx)", pre, post, post / pre,
    )

    registry.log_event(
        "kopep_diagnosis",
        f"Verdict: {verdict}. OOS ADF p {oos_d['adf_p']:.4f}, refit R2 "
        f"{oos_d['refit_r2']:.4f}, beta drift {100 * beta_drift:.1f}%, half-life "
        f"{oos_d['half_life_days']:.0f}d against {IS_HALF_LIFE:.0f}d in-sample. "
        f"Descriptive only, no trials.",
    )

    table = pd.DataFrame({"in-sample": is_d, "out-of-sample": oos_d}).T
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLE_DIR / "ext_kopep_diagnosis.csv")
    (TABLE_DIR / "ext_kopep_diagnosis.md").write_text(
        "# Why KO/PEP collapsed out-of-sample\n\n"
        "Same spread, same in-sample beta, two periods. Thresholds declared at 15:55 "
        "before computing.\n\n"
        + table.round(4).to_markdown()
        + f"\n\n## Verdict: {verdict}\n\n"
          f"| Hypothesis | Test | Value | Threshold | |\n|---|---|---|---|---|\n"
          f"| (a) broke | ADF p | {oos_d['adf_p']:.4f} | > {BROKEN_ADF_P} | "
          f"{'YES' if oos_d['adf_p'] > BROKEN_ADF_P else 'no'} |\n"
          f"| (a) broke | refit R² | {oos_d['refit_r2']:.4f} | < {BROKEN_R2} | "
          f"{'YES' if oos_d['refit_r2'] < BROKEN_R2 else 'no'} |\n"
          f"| (a) broke | beta drift | {100 * beta_drift:.1f}% | > "
          f"{100 * BROKEN_BETA_DRIFT:.0f}% | "
          f"{'YES' if beta_drift > BROKEN_BETA_DRIFT else 'no'} |\n"
          f"| (b) slower | half-life | {oos_d['half_life_days']:.0f}d | > "
          f"{SLOW_HALF_LIFE_MULTIPLE * IS_HALF_LIFE:.0f}d | "
          f"{'YES' if slower else 'no'} |\n\n"
          f"Median rolling half-life: **{pre:.0f} days before the split, {post:.0f} "
          f"after** ({post / pre:.1f}x).\n\n"
          f"The signal holds a position for **{is_d['mean_hold']:.0f} days** on average "
          f"in-sample and **{oos_d['mean_hold']:.0f} days** out-of-sample, against a "
          f"half-life of {is_d['half_life_days']:.0f} and "
          f"{oos_d['half_life_days']:.0f} days respectively.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(rolling, is_d, oos_d), "ext_kopep_diagnosis")
    logger.info("diagnosis complete")


if __name__ == "__main__":
    setup_logging()
    main()
