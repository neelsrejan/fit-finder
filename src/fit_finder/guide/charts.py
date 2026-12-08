"""Plotly figures for one step at a time.

Colors match the Streamlit theme: navy bars on the warm paper background.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

NAVY = "#0B3A5B"
INK = "#1C2830"
ROSE = "#8C2F3B"
SAND = "#C4A574"


def _finish(fig: go.Figure, title: str) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color=INK)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=INK, family="sans-serif", size=13),
        margin=dict(l=16, r=16, t=48, b=16),
        height=380,
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, tickfont=dict(color=INK, size=16))
    fig.update_yaxes(gridcolor="#E7EEF2", tickfont=dict(color=INK, size=16))
    return fig


def fit_mix_figure(profile: dict) -> go.Figure:
    order = ["fit", "small", "large"]
    counts = profile.get("fit") or {}
    fig = go.Figure(
        go.Bar(
            x=order,
            y=[int(counts.get(name, 0)) for name in order],
            marker_color=[NAVY, ROSE, SAND],
        )
    )
    fig.update_yaxes(title=dict(text="Number of reviews", font=dict(color=INK, size=16)))
    return _finish(fig, "Reviews by the word the shopper used")


def probability_figure(prediction: dict) -> go.Figure:
    order = ["small", "fit", "large"]
    probs = prediction.get("probabilities") or {}
    fig = go.Figure(
        go.Bar(
            x=order,
            y=[float(probs.get(name, 0.0)) for name in order],
            marker_color=[ROSE, NAVY, SAND],
        )
    )
    fig = _finish(fig, "Chance of each word")
    fig.update_xaxes(title=dict(text="Fit word", font=dict(color=INK, size=16)))
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    return fig


def review_count_figure(recommendations: list[dict]) -> go.Figure:
    """How many reviews each similar item has. Labels are Item 1, Item 2, and so on."""
    labels = [f"Item {index}" for index in range(1, len(recommendations) + 1)]
    counts = [int(row["n_reviews"]) for row in recommendations]
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=counts,
            marker_color=NAVY,
            hovertemplate="%{x}<br>%{y} reviews<extra></extra>",
        )
    )
    fig = _finish(fig, "How many reviews each similar item has")
    fig.update_xaxes(title=dict(text="Similar item", font=dict(color=INK, size=16)))
    fig.update_yaxes(title=dict(text="Number of reviews", font=dict(color=INK, size=16)))
    return fig


def fit_rate_figure(recommendations: list[dict]) -> go.Figure:
    labels = [str(row["item_id"]) for row in recommendations]
    rates = [float(row["fit_rate"]) for row in recommendations]
    fig = go.Figure(go.Bar(x=rates, y=labels, orientation="h", marker_color=NAVY))
    fig.update_xaxes(tickformat=".0%", range=[0, 1])
    fig.update_layout(yaxis=dict(autorange="reversed"))
    return _finish(fig, "Historical fit rate of the ranked items")


APPROACH_LABELS = {
    "majority": "Most common word",
    "logistic": "Simple score",
    "lightgbm": "Many small rules",
}


def logloss_figure(metrics: dict) -> go.Figure:
    chosen = metrics["chosen_model"]
    names = list(APPROACH_LABELS)
    values = [float(metrics["test"][name]["log_loss"]) for name in names]
    colors = [NAVY if name == chosen else "#9BB4C4" for name in names]
    fig = go.Figure(
        go.Bar(x=[APPROACH_LABELS[name] for name in names], y=values, marker_color=colors)
    )
    fig = _finish(fig, "How often each approach misses (lower is better)")
    fig.update_xaxes(title=dict(text="Approach", font=dict(color=INK, size=16)), tickangle=0)
    fig.update_yaxes(title=dict(text="Average miss", font=dict(color=INK, size=16)))
    return fig


def experiment_figure(experiment: dict) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            x=["No-suggestion group", "Suggestion group"],
            y=[float(experiment["return_rate_no_recs"]), float(experiment["return_rate_recs"])],
            marker_color=[SAND, NAVY],
        )
    )
    fig = _finish(fig, "Proxy return rate (bad-fit reviews: small or large) by group")
    fig.update_xaxes(title=dict(text="Group", font=dict(color=INK, size=16)))
    fig.update_yaxes(
        title=dict(text="Proxy return rate (bad-fit reviews: small or large)", font=dict(color=INK, size=16)),
        tickformat=".1%",
    )
    return fig


def made_up_file_figure(hm: dict) -> go.Figure:
    """Hit rate on the synthetic purchase file. Not store customers."""
    labels = ["Similar-item list", "Purchase-history list"]
    values = [
        float(hm["content"]["hit_rate"]),
        float(hm["collaborative_filtering"]["hit_rate"]),
    ]
    texts = [f"{round(value * 1000) / 10:.1f}%" for value in values]
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            marker_color=[NAVY, SAND],
            text=texts,
            textposition="outside",
        )
    )
    fig = _finish(fig, "Made-up purchase file, share of lists that found a kept item")
    fig.update_xaxes(title=dict(text="List", font=dict(color=INK, size=16)))
    fig.update_yaxes(
        title=dict(text="Share of tries", font=dict(color=INK, size=16)),
        tickformat=".0%",
        range=[0, 1],
    )
    return fig


def comparison_frame(metrics: dict) -> pd.DataFrame:
    rows = []
    for name in ("majority", "logistic", "lightgbm"):
        block = metrics["test"][name]
        rows.append(
            {
                "Approach": APPROACH_LABELS[name],
                "Picked": "Yes" if name == metrics["chosen_model"] else "No",
                "Average miss": f"{float(block['log_loss']):.2f}",
                "Called correctly (%)": f"{float(block['accuracy']):.0%}",
                "Less common words (%)": f"{float(block['macro_f1']):.0%}",
                "Chance drift (%)": f"{float(block['ece']):.1%}",
            }
        )
    return pd.DataFrame(rows)


def request_frame(request: dict) -> pd.DataFrame:
    rows = [{"field": key, "value": "" if value is None else str(value)} for key, value in request.items()]
    return pd.DataFrame(rows)


def recommendation_frame(recommendations: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(recommendations)
    if frame.empty:
        return frame
    show = [column for column in ("item_id", "source", "n_reviews", "fit_rate", "median_fit_size", "score", "why", "price_filter") if column in frame.columns]
    out = frame.loc[:, show].copy()
    if "fit_rate" in out.columns:
        out["fit_rate"] = out["fit_rate"].map(lambda value: round(float(value), 3))
    if "score" in out.columns:
        out["score"] = out["score"].map(lambda value: round(float(value), 3))
    return out


def simulated_table(walk: dict) -> pd.DataFrame:
    experiment = walk["experiment"]
    hm = walk["hm"]
    rows = [
        {
            "piece": "Proxy return rate (bad-fit reviews: small or large), no recommendations",
            "value": f"{experiment['return_rate_no_recs']:.1%}",
            "kind": "simulated",
        },
        {
            "piece": "Proxy return rate (bad-fit reviews: small or large), recommendations",
            "value": f"{experiment['return_rate_recs']:.1%}",
            "kind": "simulated",
        },
        {
            "piece": "Illustrative dollars at the assumed $20 per return",
            "value": f"{experiment['illustrative_dollars']:.0f}",
            "kind": "simulated",
        },
        {
            "piece": "Content list hit rate @3",
            "value": f"{hm['content']['hit_rate']:.4f}",
            "kind": "synthetic fixture",
        },
        {
            "piece": "Item-item list hit rate @3",
            "value": f"{hm['collaborative_filtering']['hit_rate']:.4f}",
            "kind": "synthetic fixture",
        },
    ]
    for extract in walk["extracts"]:
        rows.append({"piece": extract["file"], "value": extract["what"], "kind": extract["kind"]})
    return pd.DataFrame(rows)
