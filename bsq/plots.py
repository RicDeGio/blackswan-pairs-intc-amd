"""Charts for the final deck.

House rules baked in, so every figure matches without thinking about it:

* One y-axis per panel. Never two scales on one chart - if you need to compare
  two different units, that is two panels.
* A fixed categorical hue order (validated for colour-vision deficiency), never
  a cycled or random colour.
* Returns heatmap is diverging: red (loss) - neutral grey - blue (gain). No
  rainbow colourmaps anywhere.
* Recessive grid and axes, thin marks, legend whenever more than one series is
  on the panel.

``tearsheet(result)`` is the one call that produces the whole figure.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

from .config import FIG_DIR, TRADING_DAYS
from .metrics import drawdown_series, equity_curve, sharpe

# -- palette ---------------------------------------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"

# fixed categorical order - assign in sequence, never cycle
SERIES = [
    "#2a78d6",  # blue
    "#eb6834",  # orange
    "#1baf7a",  # aqua
    "#eda100",  # yellow
    "#e87ba4",  # magenta
    "#008300",  # green
    "#4a3aa7",  # violet
    "#e34948",  # red
]
LOSS = "#d03b3b"
GAIN = "#2a78d6"
NEUTRAL = "#f0efec"

DIVERGING = LinearSegmentedColormap.from_list("bsq_div", [LOSS, NEUTRAL, GAIN], N=256)


def set_style() -> None:
    """Apply the house matplotlib style. Called automatically by the plots."""
    mpl.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "axes.edgecolor": BASELINE,
            "axes.labelcolor": INK_2,
            "axes.titlecolor": INK,
            "axes.titleweight": "semibold",
            "axes.titlesize": 11,
            "axes.labelsize": 9.5,
            "axes.grid": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "text.color": INK,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "lines.linewidth": 1.8,
            "lines.solid_capstyle": "round",
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "DejaVu Sans", "sans-serif"],
            "figure.dpi": 110,
        }
    )


def _as_returns(obj) -> pd.Series:
    """Accept a BacktestResult, a walk-forward dict, or a plain Series."""
    if hasattr(obj, "returns"):
        return obj.returns
    if isinstance(obj, dict) and "oos_returns" in obj:
        return obj["oos_returns"]
    return pd.Series(obj).dropna()


def _pct(ax, axis: str = "y") -> None:
    fmt = mpl.ticker.FuncFormatter(lambda v, _: f"{v:.0%}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


# --------------------------------------------------------------------------
# single panels
# --------------------------------------------------------------------------
def plot_equity(strategies, ax=None, log: bool = True, title: str = "Cumulative return"):
    """Equity curves. ``strategies`` is a Series/result, or a label->series dict."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 4))
    if not isinstance(strategies, dict):
        strategies = {getattr(strategies, "name", None) or "Strategy": strategies}

    for i, (label, obj) in enumerate(strategies.items()):
        eq = equity_curve(_as_returns(obj))
        ax.plot(eq.index, eq.to_numpy(), color=SERIES[i % len(SERIES)], label=str(label))

    if log:
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(mpl.ticker.FuncFormatter(lambda v, _: f"{v:.3g}x"))
        ax.set_ylabel("Growth of 1 (log)")
    else:
        ax.set_ylabel("Growth of 1")

    ax.axhline(1.0, color=BASELINE, lw=0.9, zorder=0)
    ax.set_title(title)
    if len(strategies) > 1:
        ax.legend(loc="upper left")
    return ax


def plot_drawdown(obj, ax=None, title: str = "Drawdown"):
    """Underwater curve - one series, so no legend; the title names it."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 2.6))
    dd = drawdown_series(_as_returns(obj))
    ax.fill_between(dd.index, dd.to_numpy(), 0.0, color=LOSS, alpha=0.22, linewidth=0)
    ax.plot(dd.index, dd.to_numpy(), color=LOSS, lw=1.4)
    worst = dd.min()
    if np.isfinite(worst):
        when = dd.idxmin()
        ax.annotate(
            f"max {worst:.1%}",
            xy=(when, worst),
            xytext=(6, 8),
            textcoords="offset points",
            fontsize=8.5,
            color=INK_2,
        )
    ax.set_ylabel("Peak to trough")
    ax.set_title(title)
    _pct(ax)
    return ax


def plot_rolling_sharpe(
    obj, ax=None, window: int = TRADING_DAYS, periods: int = TRADING_DAYS, title=None
):
    """Rolling Sharpe - shows whether the edge is persistent or one lucky year."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 2.6))
    r = _as_returns(obj)
    window = min(window, max(len(r) // 3, 20))
    roll = (
        r.rolling(window).mean() / r.rolling(window).std(ddof=1) * np.sqrt(periods)
    ).dropna()
    ax.plot(roll.index, roll.to_numpy(), color=SERIES[0], lw=1.6)
    ax.axhline(0.0, color=BASELINE, lw=1.0)
    full = sharpe(r, periods=periods)
    if np.isfinite(full):
        ax.axhline(full, color=MUTED, lw=1.0, ls="--")
        ax.annotate(
            f"full sample {full:.2f}",
            xy=(roll.index[0] if len(roll) else r.index[0], full),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8,
            color=INK_2,
        )
    ax.set_ylabel("Sharpe")
    ax.set_title(title or f"Rolling Sharpe ({window} bars)")
    return ax


def plot_monthly_heatmap(obj, ax=None, title: str = "Monthly returns"):
    """Year x month grid. Diverging: red loss, grey flat, blue gain."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 4))
    r = _as_returns(obj)
    monthly = (1.0 + r).resample("ME").prod() - 1.0
    if monthly.empty:
        ax.set_axis_off()
        return ax

    tbl = pd.DataFrame(
        {"year": monthly.index.year, "month": monthly.index.month, "ret": monthly.to_numpy()}
    ).pivot(index="year", columns="month", values="ret")
    tbl = tbl.reindex(columns=range(1, 13))

    lim = float(np.nanmax(np.abs(tbl.to_numpy()))) or 0.01
    norm = TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim)
    ax.imshow(tbl.to_numpy(), cmap=DIVERGING, norm=norm, aspect="auto")

    ax.set_xticks(range(12))
    ax.set_xticklabels(["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
    ax.set_yticks(range(len(tbl.index)))
    ax.set_yticklabels(tbl.index)
    ax.grid(False)

    # direct labels - the relief that the palette's contrast warning requires
    small = len(tbl.index) <= 14
    for i in range(tbl.shape[0]):
        for j in range(tbl.shape[1]):
            v = tbl.to_numpy()[i, j]
            if np.isfinite(v) and small:
                ax.text(
                    j, i, f"{v * 100:.0f}", ha="center", va="center",
                    fontsize=6.6, color=INK,
                )
    ax.set_title(title + "  (%)" if small else title)
    return ax


def plot_return_dist(obj, ax=None, periods: int = TRADING_DAYS, title: str = "Return distribution"):
    """Histogram with the 5% VaR marked."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(5, 3))
    r = _as_returns(obj)
    ax.hist(r.to_numpy(), bins=60, color=SERIES[0], alpha=0.85, linewidth=0)
    v95 = r.quantile(0.05)
    ax.axvline(v95, color=LOSS, lw=1.6)
    ax.annotate(
        f"VaR 95%  {v95:.2%}",
        xy=(v95, ax.get_ylim()[1] * 0.85),
        xytext=(6, 0),
        textcoords="offset points",
        fontsize=8.5,
        color=INK_2,
    )
    ax.axvline(0.0, color=BASELINE, lw=1.0)
    ax.set_xlabel("Period return")
    ax.set_ylabel("Count")
    ax.set_title(title)
    _pct(ax, "x")
    return ax


def plot_exposure(result, ax=None, title: str = "Exposure"):
    """Net and gross exposure - the sanity check on leverage."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 2.4))
    net = result.weights.sum(axis=1)
    gross = result.weights.abs().sum(axis=1)
    ax.plot(net.index, net.to_numpy(), color=SERIES[0], label="Net")
    ax.plot(gross.index, gross.to_numpy(), color=SERIES[1], label="Gross")
    ax.axhline(0.0, color=BASELINE, lw=1.0)
    ax.set_ylabel("Weight sum")
    ax.set_title(title)
    ax.legend(loc="upper left", ncols=2)
    return ax


def plot_param_sensitivity(sweep: pd.DataFrame, x: str, metric: str = "Sharpe", ax=None):
    """Metric vs one parameter. A single sharp peak means you curve-fitted."""
    set_style()
    if ax is None:
        _, ax = plt.subplots(figsize=(5, 3))
    g = sweep.groupby(x)[metric].mean().sort_index()
    ax.plot(g.index, g.to_numpy(), color=SERIES[0], marker="o", markersize=5)
    ax.axhline(0.0, color=BASELINE, lw=1.0)
    ax.set_xlabel(x)
    ax.set_ylabel(metric)
    ax.set_title(f"{metric} vs {x}")
    return ax


# --------------------------------------------------------------------------
# the full figure
# --------------------------------------------------------------------------
def tearsheet(
    result,
    title: str = "Strategy",
    benchmark=None,
    benchmark_label: str = "Benchmark",
    periods: int | None = None,
    save: str | None = None,
):
    """Five-panel summary figure: the one chart that goes on the slide.

    ``result`` is a BacktestResult, a return Series, or a walk-forward dict.
    Pass ``benchmark`` (same shapes) to overlay it on the equity panel.
    """
    set_style()
    r = _as_returns(result)
    per = periods or getattr(result, "periods", TRADING_DAYS)

    fig = plt.figure(figsize=(13, 9.5))
    gs = fig.add_gridspec(3, 2, height_ratios=[1.25, 1.0, 1.0], hspace=0.42, wspace=0.22)

    curves = {title: r}
    if benchmark is not None:
        curves[benchmark_label] = _as_returns(benchmark)
    # the suptitle already names the strategy - do not repeat it here
    plot_equity(curves, ax=fig.add_subplot(gs[0, :]), title="Cumulative return")

    plot_drawdown(r, ax=fig.add_subplot(gs[1, 0]))
    plot_rolling_sharpe(r, ax=fig.add_subplot(gs[1, 1]), periods=per)
    plot_monthly_heatmap(r, ax=fig.add_subplot(gs[2, 0]))
    plot_return_dist(r, ax=fig.add_subplot(gs[2, 1]), periods=per)

    fig.suptitle(title, fontsize=13.5, fontweight="semibold", color=INK, y=0.975)
    if save:
        save_fig(fig, save)
    return fig


def save_fig(fig, name: str, dpi: int = 160) -> str:
    """Save into outputs/figures and return the path (paste it in the report)."""
    if not name.lower().endswith((".png", ".pdf", ".svg")):
        name += ".png"
    path = FIG_DIR / name
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor=SURFACE)
    print(f"saved {path}")
    return str(path)
