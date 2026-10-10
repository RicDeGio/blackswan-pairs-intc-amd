"""Tests for the figure helpers.

Only the parts that can silently produce a wrong picture are covered here:
a chart that looks plausible but is mis-scaled is worse than one that crashes.
"""
from __future__ import annotations

import math

import plotly.graph_objects as go
import pytest

from bsq import figures as fx


def test_end_label_on_log_axis_converts_to_exponent() -> None:
    """A log-axis label must be placed at log10(y), not at y.

    Notes
    -----
    Regression test. Passing the raw value put an INTC label at 10**19800 and
    stretched the panel's axis to 1e84, which rendered both price series as
    flat lines at the bottom of the chart.
    """
    fig = go.Figure()
    fx.end_label(fig, x=0, y=19800.0, text="INTC", colour=fx.LEG_COLOUR["INTC"], log_y=True)
    assert fig.layout.annotations[0].y == pytest.approx(math.log10(19800.0))


def test_end_label_on_linear_axis_is_unchanged() -> None:
    """A linear-axis label keeps the value it was given."""
    fig = go.Figure()
    fx.end_label(fig, x=0, y=0.46, text="corr", colour=fx.INK_2)
    assert fig.layout.annotations[0].y == pytest.approx(0.46)


def test_log_label_rejects_non_positive_y() -> None:
    """A non-positive value on a log axis is an error, not a silent NaN."""
    fig = go.Figure()
    with pytest.raises(ValueError, match="positive"):
        fx.end_label(fig, x=0, y=0.0, text="x", colour=fx.INK, log_y=True)


def test_both_legs_have_distinct_fixed_colours() -> None:
    """Colour means 'which ticker' across the whole deliverable."""
    assert set(fx.LEG_COLOUR) == {"INTC", "AMD"}
    assert fx.LEG_COLOUR["INTC"] != fx.LEG_COLOUR["AMD"]


def test_first_axis_reference_has_no_number() -> None:
    """Plotly spells the first axis 'x', never 'x1', and rejects 'x1'.

    Notes
    -----
    Regression test. Three separate figures in this project crashed at render
    time on an f-string that produced 'x1 domain' or 'y1 domain'.
    """
    assert fx.axis_ref(1, "x") == "x domain"
    assert fx.axis_ref(1, "y") == "y domain"


def test_later_axis_references_are_numbered() -> None:
    """Every axis after the first carries its index."""
    assert fx.axis_ref(2, "x") == "x2 domain"
    assert fx.axis_ref(4, "y") == "y4 domain"


def test_axis_reference_without_domain() -> None:
    """Data-coordinate references drop the suffix."""
    assert fx.axis_ref(1, "y", domain=False) == "y"
    assert fx.axis_ref(3, "x", domain=False) == "x3"


def test_axis_reference_rejects_bad_input() -> None:
    """Zero-based indices and stray axis names are caught, not rendered."""
    with pytest.raises(ValueError, match="one-based"):
        fx.axis_ref(0)
    with pytest.raises(ValueError, match="must be"):
        fx.axis_ref(1, "z")
