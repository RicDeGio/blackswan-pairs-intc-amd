"""Plotly figures for the pairs project, in one house style.

Every figure in the deliverable is built through :func:`style` so the whole set
reads as one system: same ink, same recessive grid, same two series colours for
the two legs throughout.

Notes
-----
Palette slots 1 (blue) and 2 (orange) from a documented categorical palette,
validated for this two-series use with ``validate_palette.js --pairs all``:
worst-pair CVD delta-E 24.7 (protan), normal-vision 33.6, both legs clear of
3:1 contrast against the light surface. The two legs keep the same colour in
every figure of the project, so colour means "which ticker" and never "which
series happens to be first".

No figure here uses two y-axes. Where two quantities of different magnitude
need to share a view they are either indexed to a common base or put in
separate stacked panels.
"""
from __future__ import annotations

import logging
import math
from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio

from .config import FIG_DIR

logger = logging.getLogger(__name__)

# --- tokens ---------------------------------------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"

#: Fixed colour per leg, used in every figure of the project.
LEG_COLOUR: dict[str, str] = {"INTC": "#2a78d6", "AMD": "#eb6834"}

NEUTRAL_BAND = "#f0efec"
GOOD = "#0ca30c"
WARNING = "#fab219"
CRITICAL = "#d03b3b"

FONT = "Inter, Segoe UI, system-ui, sans-serif"


def style(
    fig: go.Figure,
    title: str,
    subtitle: str = "",
    height: int = 520,
    showlegend: bool = True,
) -> go.Figure:
    """Apply the project house style to a figure, in place.

    Parameters
    ----------
    fig
        Figure to restyle.
    title
        Short title. Says what the reader is looking at, not what the code did.
    subtitle
        Optional second line, rendered smaller and in secondary ink. Use it for
        the sample, the units, or the one caveat the reader needs.
    height
        Figure height in pixels.
    showlegend
        Whether to show the legend. Pass ``False`` for single-series figures,
        where the title already names the series.

    Returns
    -------
    go.Figure
        The same figure, restyled.
    """
    heading = title if not subtitle else (
        f"{title}<br><span style='font-size:13px;color:{INK_2}'>{subtitle}</span>"
    )
    fig.update_layout(
        title={"text": heading, "x": 0, "xanchor": "left", "font": {"size": 19, "color": INK}},
        height=height,
        font={"family": FONT, "size": 13, "color": INK_2},
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        margin={"l": 64, "r": 108, "t": 84, "b": 56},
        showlegend=showlegend,
        legend={
            "orientation": "h",
            "yanchor": "bottom", "y": 1.0,
            "xanchor": "right", "x": 1.0,
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 12},
        },
        hovermode="x unified",
        hoverlabel={"bgcolor": SURFACE, "bordercolor": GRID, "font": {"family": FONT, "size": 12}},
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=BASELINE, linewidth=1, ticks="outside", tickcolor=BASELINE,
        tickfont={"color": MUTED, "size": 12}, title_font={"color": INK_2, "size": 12},
        showspikes=True, spikemode="across", spikethickness=1,
        spikecolor=BASELINE, spikedash="dot",
    )
    fig.update_yaxes(
        showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False,
        linecolor="rgba(0,0,0,0)", ticks="",
        tickfont={"color": MUTED, "size": 12}, title_font={"color": INK_2, "size": 12},
    )
    return fig


def end_label(
    fig: go.Figure,
    x: object,
    y: float,
    text: str,
    colour: str,
    row: int | None = None,
    log_y: bool = False,
) -> None:
    """Write a direct label just past the end of a series.

    Parameters
    ----------
    fig
        Figure to annotate.
    x
        X position of the series' last point.
    y
        Y position of the series' last point, in data units.
    text
        Label text, normally the ticker.
    colour
        Series colour. Used for the label text so identity is not carried by
        the line alone.
    row
        Subplot row, when the figure has stacked panels. ``None`` for a single
        panel figure.
    log_y
        Set when the target y axis is logarithmic.

    Raises
    ------
    ValueError
        If ``log_y`` is set and ``y`` is not strictly positive.

    Notes
    -----
    Annotation coordinates on a Plotly log axis are interpreted as the
    *exponent*, not the value, so passing a raw price to a log panel silently
    places the label at ``10 ** price`` and drags the whole axis range with it.
    ``log_y`` converts for the caller rather than leaving that trap open.

    Direct labels are what let these figures stay readable in print and for a
    reader who cannot separate the two hues; the legend is a second channel,
    not the only one.
    """
    if log_y:
        if y <= 0:
            raise ValueError(f"log_y label needs a positive y, got {y}")
        y = math.log10(y)
    kw = {"row": row, "col": 1} if row is not None else {}
    fig.add_annotation(
        x=x, y=y, text=f"<b>{text}</b>", showarrow=False,
        xanchor="left", xshift=8, font={"color": colour, "size": 12}, **kw,
    )


def save(fig: go.Figure, name: str, width: int = 1100) -> dict[str, Path]:
    """Write a figure to ``outputs/figures``.

    Saves interactive HTML and, where ``kaleido`` is available, a static PNG.

    Parameters
    ----------
    fig
        Figure to write.
    name
        Base filename, without extension.
    width
        Pixel width for the PNG export.

    Returns
    -------
    dict of str to pathlib.Path
        Paths actually written, keyed ``"html"`` and optionally ``"png"``.

    Notes
    -----
    HTML is the primary format: the guidelines ask for live, interactive
    charting, and these are time series where hovering a date is the whole
    point. The PNG is a convenience for the writeup and is skipped silently if
    ``kaleido`` is not installed, so a missing optional dependency never breaks
    a phase run.
    """
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    html_path = FIG_DIR / f"{name}.html"
    pio.write_html(fig, html_path, include_plotlyjs="cdn", full_html=True)
    written["html"] = html_path

    # Kaleido drives a headless browser and fails transiently under load, so
    # one retry. A failure that survives the retry is logged as a warning, not
    # swallowed: a figure quietly missing from a deliverable is worse than a
    # noisy build.
    png_path = FIG_DIR / f"{name}.png"
    last: Exception | None = None
    for attempt in (1, 2):
        try:
            fig.write_image(
                png_path, width=width, height=fig.layout.height or 520, scale=2
            )
            written["png"] = png_path
            break
        except Exception as exc:  # noqa: BLE001 - optional export, never fatal
            last = exc
            logger.debug("PNG export attempt %d failed for %s", attempt, name)
    if "png" not in written:
        logger.warning(
            "PNG export FAILED for %s after 2 attempts (%s: %s). The HTML was "
            "written; regenerate the PNG before delivering.",
            name, type(last).__name__, last,
        )

    logger.info("figure saved: %s", ", ".join(p.name for p in written.values()))
    return written


def axis_ref(index: int, axis: str = "x", domain: bool = True) -> str:
    """Build the Plotly axis reference string for a one-based subplot index.

    Parameters
    ----------
    index
        One-based subplot number, as ``make_subplots`` counts them.
    axis
        ``"x"`` or ``"y"``.
    domain
        Append ``" domain"`` to reference the axis's 0-1 domain rather than
        its data coordinates.

    Returns
    -------
    str
        For example ``"x domain"`` for index 1 and ``"x3 domain"`` for index 3.

    Raises
    ------
    ValueError
        If ``index`` is below 1 or ``axis`` is not ``"x"`` or ``"y"``.

    Notes
    -----
    Plotly numbers the first axis of a figure ``"x"``, not ``"x1"``, and
    rejects ``"x1"`` outright. Writing the obvious f-string therefore works on
    every subplot except the first, which is the worst possible failure mode:
    it survives development on a multi-panel figure and crashes when the
    annotation lands on panel one. This has cost three separate debugging
    rounds in this project, so it is a named function with a test rather than
    a thing to remember.
    """
    if index < 1:
        raise ValueError(f"subplot indices are one-based, got {index}")
    if axis not in ("x", "y"):
        raise ValueError(f"axis must be 'x' or 'y', got {axis!r}")
    name = axis if index == 1 else f"{axis}{index}"
    return f"{name} domain" if domain else name
