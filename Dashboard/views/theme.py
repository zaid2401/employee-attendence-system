"""
Shared chart styling and small UI helpers.

Keeping the palette and axis chrome in one module means every chart in
every page reads as one system, and a change to the house style takes
effect everywhere at once.
"""

from __future__ import annotations

import plotly.graph_objects as go

# Categorical slots assigned in fixed order, never cycled. The low-contrast
# slots (aqua, yellow) always carry visible direct labels.
SERIES_1 = "#2a78d6"   # blue
SERIES_2 = "#eb6834"   # orange
SERIES_3 = "#1baf7a"   # aqua
SERIES_4 = "#eda100"   # yellow

POSITIVE = "#1baf7a"
CAUTION = "#eda100"
WARNING = "#eb6834"
CRITICAL = "#c83a2e"

SURFACE = "#fcfcfb"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
BASELINE = "#c3c2b7"

FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", sans-serif'

BRADFORD_COLOURS = {
    "Acceptable": POSITIVE,
    "Concern": CAUTION,
    "Serious Concern": WARNING,
    "Critical": CRITICAL,
}

RISK_COLOURS = {"Low": POSITIVE, "Medium": CAUTION, "High": CRITICAL}


def style_axes(fig: go.Figure, show_y_grid: bool = True,
               y_title: str = "", x_title: str = "") -> go.Figure:
    """Applies the shared chrome: recessive grid, hairline baseline, muted ink."""
    fig.update_layout(
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(family=FONT_FAMILY, color=INK_SECONDARY, size=12),
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False,
        hoverlabel=dict(font_family=FONT_FAMILY, bgcolor="#ffffff",
                        bordercolor=BASELINE, font_color=INK_PRIMARY),
    )
    fig.update_xaxes(
        title_text=x_title, showgrid=False, linecolor=BASELINE, linewidth=1,
        tickfont=dict(color=INK_MUTED), title_font=dict(color=INK_MUTED, size=11),
    )
    fig.update_yaxes(
        title_text=y_title, showgrid=show_y_grid, gridcolor=GRIDLINE, gridwidth=1,
        zeroline=False, linecolor="rgba(0,0,0,0)",
        tickfont=dict(color=INK_MUTED), title_font=dict(color=INK_MUTED, size=11),
    )
    return fig


def bar_chart(categories, values, color=SERIES_1, value_fmt="{:.1f}",
              y_title="", horizontal=False, colors=None, height=340) -> go.Figure:
    """Single-series bar with rounded ends and direct value labels.

    A single series needs no legend -- the chart title names it.
    """
    labels = [value_fmt.format(v) for v in values]
    marker_colour = colors if colors is not None else color

    if horizontal:
        fig = go.Figure(go.Bar(
            y=list(categories), x=list(values), orientation="h",
            marker_color=marker_colour, marker_cornerradius=4,
            text=labels, textposition="outside",
            textfont=dict(color=INK_SECONDARY, size=11),
            hovertemplate="%{y}<br>%{x}<extra></extra>",
        ))
        fig.update_layout(yaxis=dict(autorange="reversed"))
        fig = style_axes(fig, show_y_grid=False, x_title=y_title)
        fig.update_xaxes(showgrid=True, gridcolor=GRIDLINE)
    else:
        fig = go.Figure(go.Bar(
            x=list(categories), y=list(values),
            marker_color=marker_colour, marker_cornerradius=4,
            text=labels, textposition="outside",
            textfont=dict(color=INK_SECONDARY, size=11),
            hovertemplate="%{x}<br>%{y}<extra></extra>",
        ))
        fig = style_axes(fig, y_title=y_title)

    fig.update_layout(bargap=0.35, height=height)
    return fig


def line_chart(x, y, y_title="", value_fmt="{:.1f}", height=340) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=list(x), y=list(y), mode="lines+markers+text",
        line=dict(color=SERIES_1, width=2.5),
        marker=dict(size=7, color=SERIES_1),
        text=[value_fmt.format(v) for v in y],
        textposition="top center",
        textfont=dict(color=INK_SECONDARY, size=10),
        hovertemplate="%{x}<br>%{y}<extra></extra>",
    ))
    fig = style_axes(fig, y_title=y_title)
    fig.update_layout(height=height)
    return fig


def grouped_bar(categories, series: dict, y_title="", height=340) -> go.Figure:
    """Two or more series side by side. A legend is required here."""
    palette = [SERIES_1, SERIES_2, SERIES_3, SERIES_4]
    fig = go.Figure()
    for index, (name, values) in enumerate(series.items()):
        fig.add_bar(x=list(categories), y=list(values), name=name,
                    marker_color=palette[index % len(palette)],
                    marker_cornerradius=4)

    fig = style_axes(fig, y_title=y_title)
    fig.update_layout(
        barmode="group", bargap=0.3, height=height, showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig


def donut_chart(labels, values, height=340) -> go.Figure:
    fig = go.Figure(go.Pie(
        labels=list(labels), values=list(values), hole=0.55,
        marker=dict(colors=[SERIES_1, SERIES_2, SERIES_3, SERIES_4][:len(labels)],
                    line=dict(color=SURFACE, width=2)),
        textinfo="label+percent",
        textfont=dict(family=FONT_FAMILY, size=11, color=INK_SECONDARY),
        hovertemplate="%{label}<br>%{value} days (%{percent})<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, showlegend=False,
        height=height, margin=dict(l=10, r=10, t=10, b=10),
        font=dict(family=FONT_FAMILY, color=INK_SECONDARY),
    )
    return fig


def scatter_chart(x, y, x_title="", y_title="", height=380) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=list(x), y=list(y), mode="markers",
        marker=dict(size=9, color=SERIES_1, opacity=0.55,
                    line=dict(width=0)),
        hovertemplate=f"{x_title}: %{{x}}<br>{y_title}: %{{y}}<extra></extra>",
    ))
    fig = style_axes(fig, y_title=y_title, x_title=x_title)
    fig.update_layout(height=height)
    return fig


def heatmap(matrix, height=460) -> go.Figure:
    """Correlation heatmap with per-cell contrast-aware labels."""
    labels = list(matrix.columns)
    values = matrix.to_numpy()

    fig = go.Figure(go.Heatmap(
        z=values, x=labels, y=labels,
        colorscale="RdBu", zmid=0, zmin=-1, zmax=1,
        showscale=True, colorbar=dict(title="r", thickness=12),
        hovertemplate="%{y} vs %{x}<br>r = %{z:.3f}<extra></extra>",
    ))

    for row in range(len(labels)):
        for col in range(len(labels)):
            value = values[row][col]
            fig.add_annotation(
                x=labels[col], y=labels[row], text=f"{value:.2f}",
                showarrow=False,
                font=dict(size=10, family=FONT_FAMILY,
                          color="#ffffff" if abs(value) > 0.55 else INK_PRIMARY),
            )

    fig.update_layout(
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        font=dict(family=FONT_FAMILY, color=INK_SECONDARY, size=11),
        xaxis=dict(tickangle=-40),
    )
    return fig


def money(value, symbol: str = "₹") -> str:
    """Formats a currency figure, degrading gracefully when it is unknown."""
    try:
        if value is None or value != value:      # NaN check without importing numpy
            return "n/a"
        return f"{symbol}{value:,.0f}"
    except (TypeError, ValueError):
        return "n/a"
