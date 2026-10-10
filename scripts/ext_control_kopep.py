"""Method control: the same diagnostic, on a pair that should be cointegrated.

Run::

    python scripts/fetch_pair.py KO PEP
    python scripts/ext_control_kopep.py

Produces ``outputs/figures/ext_control_kopep.*`` and
``outputs/tables/ext_control_kopep.md``.

Notes
-----
**This is a control on the instrument, not a second study.** INTC/AMD was fixed
at 09:30 and remains the result. The negative finding there is ambiguous
between "this pair is not cointegrated" and "this pipeline would find nothing
anywhere", and only running the identical code on a pair the textbooks treat
as the canonical cointegrated example can separate those.

Same code, same split date, same log-price regression, and the **window matched
to INTC/AMD** (1980-03-17 onward) so the pair is the only thing that differs.
KO/PEP has history back to 1972; those extra years are reported as context, not
as the control.

Declared in the ``PREREGISTRATION.md`` amendment of 15:30, including the gate
that decides whether a backtest follows: ADF p < 0.05 **and** half-life < 252
trading days, both required. A spread can be statistically stationary and still
revert too slowly to trade, which is exactly what INTC/AMD's 57-year half-life
represents.

Trial accounting: KO/PEP is a different hypothesis about a different pair, so
the Deflated Sharpe for INTC/AMD still discounts 18 trials and is not
recomputed against an inflated total. No run here could have been selected as
the reported result, which was frozen at 10:17:50.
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

CONTROL = ("KO", "PEP")

#: Start of the window matched to INTC/AMD, so the pair is the only difference.
MATCHED_START = "1980-03-17"

#: The gate, fixed in the 15:30 amendment. Both conditions required.
GATE_ADF_P = 0.05
GATE_HALF_LIFE = 252

#: Colours for the control pair. Slots 3 and 4 of the validated palette, kept
#: distinct from INTC blue and AMD orange so no reader confuses the two studies.
CONTROL_COLOUR = {"KO": "#1baf7a", "PEP": "#4a3aa7"}


def diagnose(px: pd.DataFrame, label: str) -> dict[str, float]:
    """Run the Phase 2a diagnostic on one price frame.

    Parameters
    ----------
    px
        Two-column in-sample price frame.
    label
        Name for the log line.

    Returns
    -------
    dict
        beta, R-squared, ADF statistic and p-value, half-life, mean crossings,
        spread mean and standard deviation.
    """
    hr = spread.fit_hedge_ratio(px, log_prices=True)
    s = spread.build_spread(px, hr)
    adf = spread.adf_test(s)
    hl = spread.half_life(s)
    out = {
        "beta": hr.beta,
        "r_squared": hr.r_squared,
        "adf_stat": adf["stat"],
        "adf_p": adf["pvalue"],
        "half_life_days": hl,
        "mean_crossings": spread.mean_crossings(s),
        "spread_sd": float(s.std()),
        "n_obs": len(px),
    }
    logger.info(
        "%s: beta %.4f, R2 %.4f, ADF p %.4f, half-life %s, %d crossings in %d days",
        label, out["beta"], out["r_squared"], out["adf_p"],
        f"{hl:.0f}d" if np.isfinite(hl) else "infinite",
        out["mean_crossings"], out["n_obs"],
    )
    return out


def build_figure(
    ko_px: pd.DataFrame,
    intc_px: pd.DataFrame,
    ko_diag: dict[str, float],
    intc_diag: dict[str, float],
) -> go.Figure:
    """Build the side-by-side spread comparison.

    Parameters
    ----------
    ko_px, intc_px
        In-sample price frames for the control and the study pair.
    ko_diag, intc_diag
        Their diagnostics.

    Returns
    -------
    go.Figure
        Each pair's spread against its own full-sample mean, on a shared date
        axis, with the diagnostic numbers on each panel.

    Notes
    -----
    Separate panels rather than one axis: the two spreads are in different log
    units and overlaying them would invite a comparison of levels, when the
    only comparison that matters is shape — does the line keep coming back to
    its own mean, or does it leave and not return.
    """
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.13,
        subplot_titles=(
            "KO / PEP - the control. A pair the textbooks call cointegrated",
            "INTC / AMD - the study",
        ),
    )

    for row, (px_, diag, colour, name) in enumerate(
        (
            (ko_px, ko_diag, CONTROL_COLOUR["KO"], "KO / PEP"),
            (intc_px, intc_diag, fx.LEG_COLOUR["INTC"], "INTC / AMD"),
        ),
        start=1,
    ):
        hr = spread.fit_hedge_ratio(px_, log_prices=True)
        s = spread.build_spread(px_, hr)
        fig.add_trace(
            go.Scatter(
                x=s.index, y=s, name=name, mode="lines", showlegend=False,
                line={"color": colour, "width": 2},
                hovertemplate="spread %{y:.3f}<extra></extra>",
            ),
            row=row, col=1,
        )
        fig.add_hline(
            y=float(s.mean()), row=row, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dash"},
            annotation_text="its own mean",
            annotation_position="bottom right",
            annotation_font={"color": fx.MUTED, "size": 11},
        )
        hl = diag["half_life_days"]
        fig.add_annotation(
            x=0.01, y=0.97,
            xref=fx.axis_ref(row, "x"), yref=fx.axis_ref(row, "y"),
            text=(
                f"R² {diag['r_squared']:.3f} &nbsp;·&nbsp; "
                f"ADF p {diag['adf_p']:.3f} &nbsp;·&nbsp; "
                f"half-life {hl:.0f}d &nbsp;·&nbsp; "
                f"<b>{diag['mean_crossings']} crossings</b>"
            ),
            showarrow=False, xanchor="left", yanchor="top",
            font={"color": colour, "size": 12},
        )

    fx.style(
        fig,
        "Is the instrument broken, or is the pair?",
        f"Identical code, identical window ({MATCHED_START} to 2014-12-31), identical "
        f"settings. The only thing that differs is which two tickers went in.",
        height=740,
    )
    fig.update_layout(margin={"l": 72, "r": 48, "t": 132, "b": 56})
    fig.update_yaxes(title_text="spread", row=1, col=1)
    fig.update_yaxes(title_text="spread", row=2, col=1)
    for ann in fig.layout.annotations[:2]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


def main() -> None:
    """Run the control and report whether the gate opens."""
    a, b = CONTROL

    ko_all = pairs.load_pair(CONTROL)
    ko_matched = ko_all.loc[ko_all.index >= pd.Timestamp(MATCHED_START)]
    ko_is = pairs.in_sample(ko_matched)
    logger.info(
        "control %s/%s on the matched window: %d in-sample days, %s to %s",
        a, b, len(ko_is), ko_is.index[0].date(), ko_is.index[-1].date(),
    )

    intc_is = pairs.in_sample(pairs.load_pair())
    assert len(intc_is) == 8777, "the study window moved"

    logger.info("=== the same diagnostic, both pairs, same window ===")
    ko_diag = diagnose(ko_is, "KO/PEP   ")
    intc_diag = diagnose(intc_is, "INTC/AMD ")

    # Free in the same pass: KO/PEP has eight more years of history. Context,
    # not the control, since changing two things at once measures neither.
    ko_full_is = pairs.in_sample(ko_all)
    logger.info("--- context: the same pair on its own full history ---")
    full_diag = diagnose(ko_full_is, "KO/PEP full")

    comparison = pd.DataFrame(
        {"KO/PEP (control)": ko_diag, "INTC/AMD (study)": intc_diag}
    ).T
    logger.info("\n%s", comparison.to_string(float_format=lambda v: f"{v:.4f}"))

    # --- the gate, exactly as declared at 15:30 ---------------------------
    passes_adf = ko_diag["adf_p"] < GATE_ADF_P
    passes_hl = ko_diag["half_life_days"] < GATE_HALF_LIFE
    gate_open = passes_adf and passes_hl

    logger.info("=== the gate declared at 15:30 ===")
    logger.info(
        "  ADF p < %.2f        : %.4f  -> %s",
        GATE_ADF_P, ko_diag["adf_p"], "PASS" if passes_adf else "FAIL",
    )
    logger.info(
        "  half-life < %d days : %.0f    -> %s",
        GATE_HALF_LIFE, ko_diag["half_life_days"], "PASS" if passes_hl else "FAIL",
    )
    logger.info("  -> backtest %s", "RUNS" if gate_open else "DOES NOT RUN")
    if not gate_open:
        logger.info(
            "     The diagnostic is the result, as declared. Not running it is the "
            "pre-registered outcome, not a gap."
        )

    logger.info("=== what the control establishes ===")
    ratio_cross = (
        ko_diag["mean_crossings"] / max(intc_diag["mean_crossings"], 1)
    )
    logger.info(
        "mean crossings: %d for the control against %d for the study, %.0fx",
        ko_diag["mean_crossings"], intc_diag["mean_crossings"], ratio_cross,
    )
    logger.info(
        "R-squared: %.3f against %.3f", ko_diag["r_squared"], intc_diag["r_squared"]
    )
    logger.info(
        "half-life: %.0f days against %.0f days",
        ko_diag["half_life_days"], intc_diag["half_life_days"],
    )
    if ko_diag["adf_p"] < intc_diag["adf_p"]:
        logger.info(
            "The instrument separates the two pairs. INTC/AMD's result is a property "
            "of INTC/AMD, not of the pipeline."
        )
    else:
        logger.info(
            "The control does NOT look better than the study. The negative finding "
            "must be stated far more cautiously than planned."
        )

    registry.log_event(
        "method_control",
        f"KO/PEP Phase 2a diagnostic on the window matched to INTC/AMD. "
        f"beta {ko_diag['beta']:.4f}, R2 {ko_diag['r_squared']:.4f}, ADF p "
        f"{ko_diag['adf_p']:.4f}, half-life {ko_diag['half_life_days']:.0f}d, "
        f"{ko_diag['mean_crossings']} crossings. Gate "
        f"{'OPEN' if gate_open else 'CLOSED'}; backtest "
        f"{'run' if gate_open else 'not run'}. Different hypothesis: the INTC/AMD "
        f"trial count stays 18.",
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(TABLE_DIR / "ext_control_kopep.csv")
    (TABLE_DIR / "ext_control_kopep.md").write_text(
        "# Method control: KO/PEP through the identical pipeline\n\n"
        f"Same code, same split, same log-price regression, same window "
        f"({MATCHED_START} to 2014-12-31). The only difference is which two tickers "
        f"went in.\n\n"
        "**This is a control on the instrument, not a second study.** INTC/AMD was "
        "fixed at 09:30 and remains the result. KO/PEP is here to separate "
        "\"this pair is not cointegrated\" from \"this pipeline finds nothing "
        "anywhere\".\n\n"
        + comparison.round(4).to_markdown()
        + "\n\n## The gate, declared at 15:30 before running\n\n"
          f"| Condition | Value | |\n|---|---|---|\n"
          f"| ADF p < {GATE_ADF_P} | {ko_diag['adf_p']:.4f} | "
          f"{'PASS' if passes_adf else 'FAIL'} |\n"
          f"| Half-life < {GATE_HALF_LIFE} days | "
          f"{ko_diag['half_life_days']:.0f} | {'PASS' if passes_hl else 'FAIL'} |\n\n"
          f"**Backtest {'runs' if gate_open else 'does not run'}.** "
        + (
            "Both conditions hold, so the eighteen declared configurations follow.\n"
            if gate_open else
            "At least one condition fails, so the diagnostic is the result. That was "
            "the pre-registered outcome, not a gap in the work.\n"
        )
        + "\n## Context: KO/PEP on its own full history\n\n"
          f"KO/PEP has usable data from 1972-06-01, eight years before INTC/AMD. On "
          f"that longer in-sample window ({full_diag['n_obs']} days): beta "
          f"{full_diag['beta']:.4f}, R² {full_diag['r_squared']:.4f}, ADF p "
          f"{full_diag['adf_p']:.4f}, half-life "
          f"{full_diag['half_life_days']:.0f} days, "
          f"{full_diag['mean_crossings']} crossings. Reported as context; the control "
          f"is the matched window, because changing two things at once measures "
          f"neither.\n\n"
          "## Trial accounting\n\n"
          "KO/PEP is a different hypothesis about a different pair, not another "
          "attempt at the INTC/AMD hypothesis. The Deflated Sharpe for INTC/AMD "
          "therefore still discounts **18** trials and is not recomputed against an "
          "inflated total. The test for multiplicity is whether a run could have been "
          "selected as the reported result; none of these could, because that result "
          "was frozen at 10:17:50 and run out-of-sample at 11:13:12.\n",
        encoding="utf-8",
    )

    fx.save(build_figure(ko_is, intc_is, ko_diag, intc_diag), "ext_control_kopep")
    logger.info("method control complete")


if __name__ == "__main__":
    setup_logging()
    main()
