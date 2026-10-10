"""Phase 4: does institutional positioning line up with the spread?

Run::

    python scripts/phase4_short_interest.py

Produces ``outputs/figures/phase4_short_interest.*``,
``outputs/figures/phase4_scatters.*`` and
``outputs/tables/phase4_tests.{csv,md}``.

Notes
-----
Runs **after** the out-of-sample unlock, and has to. The source serves a
rolling twelve months, which falls entirely inside the withheld period, so
computing the spread over it requires data that was locked until 11:13 UTC.
Running this phase in brief order, before the unlock, would have been a
back-door look at the out-of-sample years while the registry still read zero
unlocks.

The four tests, the Bonferroni threshold and the power calculation were fixed
in the ``PREREGISTRATION.md`` amendment of 13:20, before any of this was
computed. At n=23 the smallest resolvable correlation is about 0.41, so the
conclusion this phase can support is bounded in advance: a null means "nothing
this large is here", never "nothing is here".
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plotly.graph_objects as go  # noqa: E402

from bsq import figures as fx  # noqa: E402
from bsq import pairs, registry, shortinterest, spread  # noqa: E402
from bsq.config import TABLE_DIR, setup_logging  # noqa: E402

logger = logging.getLogger(__name__)

ALPHA = 0.05
N_TESTS = 4
BONFERRONI = ALPHA / N_TESTS
ZSCORE_WINDOW = 60


def spread_at(dates: pd.DatetimeIndex, series: pd.Series) -> pd.Series:
    """Value of a daily series on, or on the last trading day before, each date.

    Parameters
    ----------
    dates
        Dates to sample at, typically settlement or publication dates.
    series
        A daily series indexed by trading date.

    Returns
    -------
    pd.Series
        One value per requested date, taken from the most recent trading day
        at or before it.

    Notes
    -----
    Backward fill only. A settlement date can land on a weekend or a holiday,
    and reaching forward to the next trading day would import a price that did
    not exist yet.
    """
    return series.reindex(series.index.union(dates)).ffill().reindex(dates)


def run_test(
    name: str,
    x: pd.Series,
    y: pd.Series,
    description: str,
) -> dict[str, object]:
    """Correlate two aligned series and report the result honestly.

    Parameters
    ----------
    name
        Short label for the test.
    x, y
        The two series. Non-overlapping and missing observations are dropped
        pairwise.
    description
        What the test is actually asking, in words.

    Returns
    -------
    dict
        Name, description, n, Pearson r, p-value, Spearman r, and whether the
        result clears the raw and Bonferroni thresholds.

    Notes
    -----
    Spearman is reported alongside Pearson without being one of the four
    declared tests: it is the same hypothesis measured robustly, not a fifth
    attempt at significance, and a large gap between the two at this sample
    size means a single point is driving the Pearson figure.
    """
    joined = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    n = len(joined)
    r, p = stats.pearsonr(joined["x"], joined["y"])
    rho, p_rho = stats.spearmanr(joined["x"], joined["y"])
    return {
        "test": name,
        "asks": description,
        "n": n,
        "pearson_r": float(r),
        "p_value": float(p),
        "spearman_r": float(rho),
        "spearman_p": float(p_rho),
        "sig_raw": bool(p < ALPHA),
        "sig_bonferroni": bool(p < BONFERRONI),
    }


def build_series_figure(
    si: dict[str, pd.DataFrame],
    rel: pd.Series,
    z_at: pd.Series,
) -> go.Figure:
    """Build the three-panel short-interest exhibit.

    Parameters
    ----------
    si
        Short-interest frames per leg.
    rel
        Relative short interest, log ratio.
    z_at
        Spread z-score sampled at the settlement dates.

    Returns
    -------
    go.Figure
        Short interest for both legs indexed to 100, the log ratio, and the
        spread z-score, stacked on a shared date axis.

    Notes
    -----
    The two legs are indexed rather than plotted raw: INTC carries roughly
    four times AMD's short interest in share terms, and the alternative to
    indexing would be a second y-axis.
    """
    a, b = pairs.PAIR
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.10,
        row_heights=[0.36, 0.32, 0.32],
        subplot_titles=(
            "Shares sold short, each leg indexed to 100 at the first settlement",
            f"Relative positioning: log(short {a}) - log(short {b})",
            f"Spread z-score, {ZSCORE_WINDOW}-day window, at the same dates",
        ),
    )

    for t in (a, b):
        s = si[t]["shares_short"]
        idx = 100 * s / s.iloc[0]
        fig.add_trace(
            go.Scatter(
                x=idx.index, y=idx, name=t, mode="lines+markers",
                line={"color": fx.LEG_COLOUR[t], "width": 2},
                marker={"size": 6},
                hovertemplate=f"{t} %{{y:.0f}}<extra></extra>",
            ),
            row=1, col=1,
        )
        fx.end_label(fig, idx.index[-1], float(idx.iloc[-1]), t, fx.LEG_COLOUR[t], row=1)
    fig.add_hline(y=100, row=1, col=1, line={"color": fx.BASELINE, "width": 1})

    fig.add_trace(
        go.Scatter(
            x=rel.index, y=rel, name="relative", mode="lines+markers",
            showlegend=False, line={"color": fx.INK_2, "width": 2},
            marker={"size": 6},
            hovertemplate="log ratio %{y:.3f}<extra></extra>",
        ),
        row=2, col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=z_at.index, y=z_at, name="z", mode="lines+markers", showlegend=False,
            line={"color": fx.LEG_COLOUR[a], "width": 2}, marker={"size": 6},
            hovertemplate="z %{y:+.2f}<extra></extra>",
        ),
        row=3, col=1,
    )
    fig.add_hline(y=0.0, row=3, col=1, line={"color": fx.BASELINE, "width": 1})
    for level in (-1.5, 1.5):
        fig.add_hline(
            y=level, row=3, col=1,
            line={"color": fx.MUTED, "width": 1, "dash": "dot"},
        )

    fx.style(
        fig,
        "Twelve months of positioning against a spread that moves in decades",
        f"All the short-interest data the free source holds: {len(rel)} fortnightly "
        f"settlements, {rel.index[0].date()} to {rel.index[-1].date()}.",
        height=860,
    )
    fig.update_layout(margin={"l": 72, "r": 108, "t": 128, "b": 56})
    for ann in fig.layout.annotations[:3]:
        ann.update(font={"size": 13, "color": fx.INK}, x=0, xanchor="left")
    return fig


AXIS_LABELS = [
    ("change in relative short interest", "change in spread"),
    ("change in relative short interest", "next fortnight's spread change"),
    ("relative short interest, log ratio", "spread z-score"),
    ("change in combined short interest", "absolute spread move"),
]


def build_scatter_figure(
    pairs_to_plot: list[tuple[str, pd.Series, pd.Series, dict[str, object]]],
    critical_r: float,
) -> go.Figure:
    """Build one scatter per declared test.

    Parameters
    ----------
    pairs_to_plot
        For each test: label, x series, y series, and the result dict.
    critical_r
        The smallest correlation this sample size can resolve.

    Returns
    -------
    go.Figure
        A two-by-two grid of scatters, each annotated with its r and p.
    """
    fig = make_subplots(
        rows=2, cols=2, horizontal_spacing=0.11, vertical_spacing=0.17,
        subplot_titles=[f"{i}. {label}" for i, (label, *_), in
                        enumerate(pairs_to_plot, 1)],
    )

    for i, (_, x, y, res) in enumerate(pairs_to_plot):
        row, col = divmod(i, 2)
        joined = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
        clears = bool(res["sig_bonferroni"])
        colour = fx.CRITICAL if clears else fx.INK_2

        fig.add_trace(
            go.Scatter(
                x=joined["x"], y=joined["y"], mode="markers", showlegend=False,
                marker={"size": 9, "color": colour, "opacity": 0.75,
                        "line": {"width": 1, "color": fx.SURFACE}},
                hovertemplate="%{x:.3f}, %{y:.3f}<extra></extra>",
            ),
            row=row + 1, col=col + 1,
        )
        if len(joined) > 2:
            slope, intercept = np.polyfit(joined["x"], joined["y"], 1)
            xs = np.array([joined["x"].min(), joined["x"].max()])
            fig.add_trace(
                go.Scatter(
                    x=xs, y=slope * xs + intercept, mode="lines", showlegend=False,
                    line={"color": colour, "width": 1, "dash": "dash"},
                    hoverinfo="skip",
                ),
                row=row + 1, col=col + 1,
            )
        fig.add_annotation(
            x=0.02, y=0.98,
            xref=fx.axis_ref(i + 1, "x"), yref=fx.axis_ref(i + 1, "y"),
            text=f"r = {res['pearson_r']:+.3f}<br>p = {res['p_value']:.3f}<br>"
                 f"n = {res['n']}",
            showarrow=False, xanchor="left", yanchor="top", align="left",
            font={"color": colour, "size": 11},
        )
        xlab, ylab = AXIS_LABELS[i]
        fig.update_xaxes(title_text=xlab, title_font={"size": 11}, row=row + 1, col=col + 1)
        fig.update_yaxes(title_text=ylab, title_font={"size": 11}, row=row + 1, col=col + 1)

    fx.style(
        fig,
        "The four declared tests, all of them",
        f"Nothing here was chosen after seeing the data. At n=23 the smallest "
        f"resolvable correlation is |r| = {critical_r:.2f}; the Bonferroni "
        f"threshold for four tests is p &lt; {BONFERRONI:.4f}.",
        height=760, showlegend=False,
    )
    fig.update_layout(margin={"l": 78, "r": 40, "t": 132, "b": 64})
    for ann in fig.layout.annotations[:4]:
        ann.update(font={"size": 12, "color": fx.INK})
    return fig


def main() -> None:
    """Pull short interest, run the four declared tests, report the limits."""
    a, b = pairs.PAIR

    unlocks = registry.events(kind="oos_unlock")
    assert unlocks, (
        "Phase 4 needs the out-of-sample period: the short-interest window "
        "falls entirely inside it. Run scripts/phase2_oos.py first."
    )
    logger.info("out-of-sample was unlocked at %s; this phase may proceed", unlocks[0][1])

    si = shortinterest.load(pairs.PAIR)
    for t, frame in si.items():
        logger.info(
            "%s: %d settlements, %s to %s, short interest %.1fM to %.1fM",
            t, len(frame), frame.index[0].date(), frame.index[-1].date(),
            frame["shares_short"].min() / 1e6, frame["shares_short"].max() / 1e6,
        )

    # days_to_cover is floored at 1.0 by the source on some rows, so it is
    # reported but never used as an input.
    floored = sum(int((f["days_to_cover"] == 1.0).sum()) for f in si.values())
    if floored:
        logger.warning(
            "%d rows report days_to_cover of exactly 1.0, which looks like a "
            "source floor rather than a measurement; the field is not used",
            floored,
        )

    px = pairs.load_pair()
    hr = spread.fit_hedge_ratio(pairs.in_sample(px), log_prices=True)
    logger.info("using the in-sample hedge ratio unchanged: beta %.6f", hr.beta)
    s = spread.build_spread(px, hr)
    z = spread.zscore(s, ZSCORE_WINDOW)

    rel = shortinterest.relative_short_interest(si[a], si[b])
    combined = np.log(si[a]["shares_short"] + si[b]["shares_short"]).reindex(rel.index)

    settle = rel.index
    pub = shortinterest.add_publication_dates(si[a]).loc[settle, "published"]

    spread_at_settle = spread_at(settle, s)
    z_at_settle = spread_at(settle, z)

    d_rel = rel.diff()
    d_combined = combined.diff()
    d_spread = spread_at_settle.diff()

    # Test 2 is the tradeable one: short interest known only at publication,
    # measured against the spread move over the fortnight AFTER it is known.
    spread_at_pub = spread_at(pd.DatetimeIndex(pub.to_numpy()), s)
    spread_at_pub.index = settle
    next_move = spread_at_pub.shift(-1) - spread_at_pub

    tests = [
        run_test(
            "1. rel SI change vs same-fortnight spread change",
            d_rel, d_spread,
            "does relative positioning move with the spread, contemporaneously?",
        ),
        run_test(
            "2. rel SI change vs NEXT fortnight, publication-lagged",
            d_rel.shift(0), next_move,
            "could you have traded it? uses the publication date, not settlement",
        ),
        run_test(
            "3. rel SI level vs spread z-score level",
            rel, z_at_settle,
            "is heavier relative shorting seen when the spread is stretched?",
        ),
        run_test(
            "4. combined SI change vs absolute spread move",
            d_combined, d_spread.abs(),
            "does crowding coincide with bigger dislocations?",
        ),
    ]

    table = pd.DataFrame(tests)
    critical = shortinterest.detectable_correlation(int(table["n"].max()))

    logger.info("=== the four declared tests ===")
    for t_ in tests:
        verdict = (
            "clears Bonferroni" if t_["sig_bonferroni"]
            else "raw p < 0.05 only" if t_["sig_raw"]
            else "not significant"
        )
        logger.info(
            "%-52s n=%2d  r=%+.3f  p=%.3f  rho=%+.3f  -> %s",
            t_["test"], t_["n"], t_["pearson_r"], t_["p_value"],
            t_["spearman_r"], verdict,
        )

    n_raw = int(table["sig_raw"].sum())
    n_bonf = int(table["sig_bonferroni"].sum())
    logger.info("--- what this sample can and cannot say ---")
    logger.info(
        "n = %d. Smallest resolvable |r| at alpha=%.2f is %.3f; 80%% power needs "
        "about %.2f.", int(table["n"].max()), ALPHA, critical, 0.55,
    )
    logger.info(
        "%d of 4 clear raw p<0.05; %d of 4 clear the Bonferroni threshold of %.4f",
        n_raw, n_bonf, BONFERRONI,
    )
    logger.info(
        "prediction written at 13:20 was that nothing survives Bonferroni: %s",
        "held" if n_bonf == 0 else "did NOT hold",
    )
    logger.info(
        "the honest conclusion is bounded by the sample, not by the result: "
        "twelve months of fortnightly data against a spread with a multi-decade "
        "half-life can only rule out a very strong association. A weak but real "
        "one would be invisible here, and nothing in this phase argues it is absent."
    )

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLE_DIR / "phase4_tests.csv", index=False)
    (TABLE_DIR / "phase4_tests.md").write_text(
        f"# Phase 4: short interest against the spread\n\n"
        f"{len(rel)} fortnightly settlements for both legs, "
        f"{rel.index[0].date()} to {rel.index[-1].date()} - the full rolling window "
        f"the free Nasdaq source holds. Hedge ratio unchanged from the in-sample "
        f"estimate ({hr.beta:.6f}).\n\n"
        f"Four tests, declared before computing them. Bonferroni threshold "
        f"p < {BONFERRONI:.4f}.\n\n"
        + table.round(4).to_markdown(index=False)
        + f"\n\n**Power.** At n={int(table['n'].max())} the smallest correlation "
          f"reaching significance is |r| = {critical:.3f}, and 80% power needs a true "
          f"|r| of roughly 0.55. This sample can only detect a very strong "
          f"relationship.\n\n"
          f"**Result.** {n_raw} of 4 clear raw p<0.05; {n_bonf} of 4 clear Bonferroni. "
          f"A null here means nothing of that size is present, not that nothing is "
          f"present.\n\n"
          f"**Publication lag.** Test 2 aligns on the publication date, roughly eight "
          f"business days after settlement - more than half a fortnight. Treating "
          f"settlement as the knowledge date would leak future information into a "
          f"series this sparse.\n",
        encoding="utf-8",
    )

    fx.save(build_series_figure(si, rel, z_at_settle), "phase4_short_interest")
    fx.save(
        build_scatter_figure(
            [
                (t_["test"].split(". ", 1)[1], x, y, t_)
                for t_, x, y in zip(
                    tests,
                    [d_rel, d_rel, rel, d_combined],
                    [d_spread, next_move, z_at_settle, d_spread.abs()],
                    strict=True,
                )
            ],
            critical,
        ),
        "phase4_scatters",
    )
    logger.info("phase 4 complete")


if __name__ == "__main__":
    setup_logging()
    main()
