"""Confusion heatmap: the cell text is the count, the color is the row share."""

from __future__ import annotations

import plotly.graph_objects as go

PAPER = "#F7F5F2"
NAVY = "#0B3A5B"
INK = "#1C2830"


def confusion_figure(matrix: list[list[float]], labels: list[str]) -> go.Figure:
    counts = [[int(value) for value in row] for row in matrix]
    shares = []
    for row in counts:
        total = sum(row)
        if total <= 0:
            shares.append([0.0 for _ in row])
        else:
            shares.append([value / total for value in row])
    figure = go.Figure(
        go.Heatmap(
            z=shares,
            x=labels,
            y=labels,
            text=counts,
            texttemplate="%{text}",
            colorscale=[[0, PAPER], [1, NAVY]],
            zmin=0,
            zmax=1,
            showscale=True,
            colorbar=dict(title="Row share", tickformat=".0%"),
            hovertemplate=(
                "Shopper said %{y}<br>Model guessed %{x}<br>Count %{text}"
                "<br>Share of this row %{z:.0%}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        paper_bgcolor=PAPER,
        plot_bgcolor=PAPER,
        font=dict(color=INK),
        margin=dict(l=40, r=20, t=30, b=40),
        xaxis_title="What the model guessed",
        yaxis_title="What the shopper said",
        yaxis=dict(autorange="reversed"),
    )
    return figure
