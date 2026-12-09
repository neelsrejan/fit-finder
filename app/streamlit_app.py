"""One scrolling walkthrough: should a retailer use shopper fit ratings to cut returns?"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from fit_finder.events.replay import PROXY_LABEL
from fit_finder.events.savings import ASSUMPTION_LABEL
from fit_finder.page.charts import confusion_figure
from fit_finder.page.load import default_assumptions, load_bundle, readout
from fit_finder.page.walk import (
    Section,
    build_sections,
    matches_insight,
    metric,
    plain_feature,
    plain_model,
    precise,
    rate,
    rating_line,
    section_reply,
)

NAVY = "#0B3A5B"
INK = "#1C2830"
PAPER = "#F7F5F2"
GRAY = "#9BB4C4"

# Headings, in page order: Data quality, Data explorer, Models, Confusion matrix,
# Feature importance, Assumptions, A/B/C design mock, Recommendation.

_STYLE = """
<style>
.block-container { padding-top: 1.2rem; }
.banner {
  background: #0B3A5B; color: #F7F5F2; padding: 0.7rem 1rem;
  border-radius: 6px; font-size: 0.95rem; margin-bottom: 0.8rem;
}
.assumption { color: #0B3A5B; font-weight: 650; }
</style>
"""


def _chart(fig: go.Figure, margin: dict | None = None) -> go.Figure:
    fig.update_layout(
        paper_bgcolor=PAPER,
        plot_bgcolor=PAPER,
        font=dict(color=INK),
        margin=margin or dict(l=40, r=20, t=48, b=40),
    )
    return fig


def _scroll(section_id: str) -> None:
    components.html(
        f"""
        <script>
        const el = window.parent.document.getElementById("walk-{section_id}");
        if (el) el.scrollIntoView({{behavior: "smooth", block: "start"}});
        </script>
        """,
        height=0,
        width=0,
    )


def _knobs() -> dict:
    defaults = default_assumptions()
    fields = {
        "knob_cost": "cost_per_return",
        "knob_follow": "follow_rate",
        "knob_orders": "orders",
        "knob_price": "average_item_price",
        "knob_lost": "lost_sale_share",
    }
    for key, field in fields.items():
        if key not in st.session_state:
            st.session_state[key] = float(defaults[field])
    return {field: float(st.session_state[key]) for key, field in fields.items()}


def _remember(section_id: str) -> None:
    shown = list(st.session_state.shown)
    if section_id not in shown:
        shown.append(section_id)
    st.session_state.shown = shown


def _open_next(index: int, n_sections: int, nxt: str | None, holder: dict) -> None:
    target = index + 2
    if nxt and target > int(st.session_state.revealed) and index + 1 < n_sections:
        st.session_state.revealed = target
        holder["scroll"] = nxt
        st.session_state.scroll_to = nxt


def main() -> None:
    st.set_page_config(page_title="Fit Finder", layout="wide")
    st.markdown(_STYLE, unsafe_allow_html=True)
    if "revealed" not in st.session_state:
        st.session_state.revealed = 1
    if "shown" not in st.session_state:
        st.session_state.shown = []
    holder = {"scroll": st.session_state.pop("scroll_to", None)}

    st.header("Should we use shopper fit ratings to cut returns?")
    st.write(
        "Shoppers write small, fit, or large. They do not write that a package came back. "
        f"A {PROXY_LABEL} uses those words as a stand-in for a return. "
        "A section stays hidden until you can say what the chart above it is showing. "
        "Ask in the box at the bottom of the section, or press Show me."
    )
    try:
        bundle = load_bundle(_ROOT)
    except FileNotFoundError as exc:
        st.error(f"The page numbers are not in this build ({exc}).")
        return

    facts = readout(bundle, 0.5, _knobs())
    sections = build_sections(facts)
    for index, section in enumerate(sections):
        if index >= int(st.session_state.revealed):
            break
        nxt = sections[index + 1].id if index + 1 < len(sections) else None
        _one(index, section, facts, holder, len(sections), nxt)


def _one(index: int, section: Section, facts: dict, holder: dict, n_sections: int, nxt: str | None) -> None:
    st.markdown(f'<div id="walk-{section.id}"></div>', unsafe_allow_html=True)
    if holder["scroll"] == section.id:
        _scroll(section.id)
        holder["scroll"] = None
        if st.session_state.get("scroll_to") == section.id:
            st.session_state.scroll_to = None
    st.header(section.title)
    st.write(section.intro)
    _visual(section, facts)
    st.subheader("How to read this")
    st.write(section.how)
    if section.id in st.session_state.shown:
        st.write(section.insight)
    _agent(index, section, facts, holder, n_sections, nxt)


def _visual(section: Section, facts: dict) -> None:
    if section.id == "quality":
        _quality(facts)
    elif section.id == "explorer":
        _explorer(facts)
    elif section.id == "models":
        _models(facts)
    elif section.id == "confusion":
        _confusion(facts)
    elif section.id == "importance":
        _importance(facts)
    elif section.id == "assumptions":
        _assumptions(facts)
    elif section.id == "replay":
        _replay(facts)
    elif section.id == "rollout":
        st.write(section.insight)


def _quality(facts: dict) -> None:
    rows = []
    for block in facts["quality"]["by_source"].values():
        for feature, share in block["missing_share"].items():
            rows.append(
                {
                    "Retailer": block["retailer"],
                    "Measurement": plain_feature(feature),
                    "Missing share": share,
                }
            )
    frame = pd.DataFrame(rows)
    figure = go.Figure()
    for retailer, color in (("Rent the Runway", NAVY), ("ModCloth", GRAY)):
        group = frame[frame["Retailer"].eq(retailer)]
        figure.add_bar(
            name=retailer,
            x=group["Measurement"],
            y=group["Missing share"],
            marker_color=color,
            customdata=[rate(value) for value in group["Missing share"]],
            hovertemplate="%{x}<br>%{fullData.name}<br>%{customdata}<extra></extra>",
        )
    figure.update_layout(
        barmode="group",
        yaxis_tickformat=".0%",
        yaxis_title="Missing share",
        xaxis_title="Measurement",
        xaxis=dict(automargin=True, tickangle=-25),
    )
    st.plotly_chart(_chart(figure, margin=dict(l=40, r=20, t=48, b=120)), use_container_width=True)


def _explorer(facts: dict) -> None:
    mix = pd.DataFrame(facts["quality"]["explorer"]["fit_mix"])
    retailers = sorted(mix["retailer"].unique())
    choice = st.selectbox("Retailer", retailers, key="explorer_retailer")
    shown = mix[mix["retailer"].eq(choice)][["fit", "reviews"]].copy()
    shown["reviews"] = shown["reviews"].map(lambda n: f"{int(n):,}")
    shown = shown.rename(columns={"fit": "Fit word", "reviews": "Reviews"})
    st.dataframe(shown, hide_index=True, use_container_width=True)


def _models(facts: dict) -> None:
    names = ["majority", "logistic", "lightgbm"]
    losses = [float(facts["test"][name]["log_loss"]) for name in names]
    figure = go.Figure(
        go.Bar(
            x=[plain_model(name) for name in names],
            y=losses,
            text=[metric(value) for value in losses],
            customdata=[precise(value) for value in losses],
            textposition="outside",
            marker_color=NAVY,
            hovertemplate="%{x}<br>Test log loss %{customdata}<extra></extra>",
        )
    )
    figure.update_layout(
        yaxis_title="Test log loss",
        xaxis_title="Model",
        yaxis_tickformat=".2f",
        xaxis=dict(automargin=True),
    )
    st.plotly_chart(_chart(figure, margin=dict(l=40, r=20, t=48, b=80)), use_container_width=True)


def _confusion(facts: dict) -> None:
    report = facts["confusion"]
    labels = list(report["classes"])
    for name in ("majority", "logistic"):
        st.subheader(plain_model(name))
        st.plotly_chart(
            confusion_figure(report["models"][name]["matrix"], labels),
            use_container_width=True,
        )


def _importance(facts: dict) -> None:
    frame = pd.DataFrame(facts["importance"])
    increases = [float(value) for value in frame["log_loss_increase"]]
    figure = go.Figure(
        go.Bar(
            x=increases,
            y=[plain_feature(str(name)) for name in frame["feature"]],
            orientation="h",
            text=[metric(value) for value in increases],
            customdata=[precise(value) for value in increases],
            textposition="outside",
            marker_color=NAVY,
            hovertemplate="%{y}<br>Increase %{customdata}<extra></extra>",
        )
    )
    figure.update_layout(
        xaxis_title="Increase in log loss",
        yaxis_title="Input",
        xaxis_tickformat=".2f",
        yaxis=dict(autorange="reversed", automargin=True),
    )
    st.plotly_chart(_chart(figure, margin=dict(l=40, r=60, t=48, b=40)), use_container_width=True)


def _assumptions(facts: dict) -> None:
    st.markdown(f"<p class='assumption'>{ASSUMPTION_LABEL}</p>", unsafe_allow_html=True)
    st.number_input("Cost per return ($)", min_value=0.0, step=1.0, format="%.0f", key="knob_cost")
    st.number_input("Follow rate", min_value=0.0, max_value=1.0, step=0.05, format="%.2f", key="knob_follow")
    st.number_input("Order volume", min_value=0.0, step=1000.0, format="%.0f", key="knob_orders")
    st.number_input("Average item price ($)", min_value=0.0, step=1.0, format="%.0f", key="knob_price")
    st.number_input("Lost-sale share", min_value=0.0, max_value=1.0, step=0.05, format="%.2f", key="knob_lost")
    if rating_line(facts):
        st.write(f"Rent the Runway ratings: {rating_line(facts)}.")


def _replay(facts: dict) -> None:
    st.markdown(f"<div class='banner'>{facts['banner']}</div>", unsafe_allow_html=True)
    names = ["A", "B", "C"]
    rates = [facts["arms"][name]["proxy_return_rate"] for name in names]
    highs = [facts["arms"][name]["wilson_high"] for name in names]
    lows = [facts["arms"][name]["wilson_low"] for name in names]
    labels = [rate(value) for value in rates]
    figure = go.Figure(
        go.Bar(
            x=names,
            y=rates,
            text=labels,
            textposition="outside",
            marker_color=NAVY,
            error_y=dict(
                type="data",
                array=[high - value for high, value in zip(highs, rates)],
                arrayminus=[value - low for value, low in zip(rates, lows)],
            ),
            hovertemplate="Group %{x}<br>%{text}<extra></extra>",
        )
    )
    figure.update_layout(
        yaxis_tickformat=".1%",
        yaxis_title=facts["label"],
        xaxis_title="Group",
    )
    st.plotly_chart(_chart(figure), use_container_width=True)


def _agent(
    index: int,
    section: Section,
    facts: dict,
    holder: dict,
    n_sections: int,
    nxt: str | None,
) -> None:
    st.subheader("Agent")
    st.write("The reply uses only this section's chart. Press Enter or Ask.")
    if not section.final:
        if st.button("Show me", key=f"show_{section.id}"):
            _remember(section.id)
            st.session_state[f"a_{section.id}"] = f"Here's the point of this section: {section.insight}"
            _open_next(index, n_sections, nxt, holder)
    with st.form(f"agent_{section.id}"):
        st.text_input("Question", key=f"q_{section.id}")
        submitted = st.form_submit_button("Ask")
    if submitted:
        question = str(st.session_state.get(f"q_{section.id}") or "")
        reply = section_reply(question, section.id, facts)
        if not section.final and matches_insight(question, reply, section):
            _remember(section.id)
            reply = f"{reply} That's the point of this section."
            _open_next(index, n_sections, nxt, holder)
        st.session_state[f"a_{section.id}"] = reply
    answer = st.session_state.get(f"a_{section.id}")
    if answer:
        st.write(answer)


main()
