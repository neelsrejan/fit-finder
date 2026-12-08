"""One page: should a retailer use shopper fit ratings to cut returns?"""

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

from fit_finder.events.replay import PROXY_LABEL
from fit_finder.events.savings import ASSUMPTION_LABEL, FORMULA
from fit_finder.page.answer import grounded_reply
from fit_finder.page.charts import confusion_figure
from fit_finder.page.load import default_assumptions, load_bundle, readout

NAVY = "#0B3A5B"
INK = "#1C2830"
PAPER = "#F7F5F2"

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


def _chart(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        paper_bgcolor=PAPER,
        plot_bgcolor=PAPER,
        font=dict(color=INK),
        margin=dict(l=40, r=20, t=48, b=40),
    )
    return fig


def _percent(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def main() -> None:
    st.set_page_config(page_title="Fit Finder", layout="wide")
    st.markdown(_STYLE, unsafe_allow_html=True)
    st.header("Should we use shopper fit ratings to cut returns?")
    st.write(
        "The reviews say small, fit, or large. They do not say that a package came back. "
        f"Every rate below is the {PROXY_LABEL}."
    )
    try:
        bundle = load_bundle(_ROOT)
    except FileNotFoundError as exc:
        st.error(f"The page numbers are not in this build ({exc}).")
        return

    _data_quality(bundle["quality"])
    _explorer(bundle["quality"])
    _models(bundle["metrics"])
    _confusion(bundle["confusion"])
    _importance(bundle["importance"])
    assumptions = _assumptions()
    threshold = st.slider("Warning threshold on P(small) + P(large)", 0.05, 0.95, 0.50, 0.05)
    facts = readout(bundle, threshold, assumptions)
    _replay(facts)
    _recommendation(facts)
    _agent(facts)


def _data_quality(quality: dict) -> None:
    st.header("Data quality")
    st.write("Share of rows missing each feature, split by retailer.")
    rows = []
    for block in quality["by_source"].values():
        for feature, share in block["missing_share"].items():
            rows.append({"Retailer": block["retailer"], "Feature": feature, "Missing share": share})
    frame = pd.DataFrame(rows)
    figure = go.Figure()
    for retailer, color in (("Rent the Runway", NAVY), ("ModCloth", "#9BB4C4")):
        group = frame[frame["Retailer"].eq(retailer)]
        figure.add_bar(name=retailer, x=group["Feature"], y=group["Missing share"], marker_color=color)
    figure.update_layout(barmode="group", yaxis_tickformat=".0%", yaxis_title="Missing share")
    st.plotly_chart(_chart(figure), use_container_width=True)


def _explorer(quality: dict) -> None:
    st.header("Data explorer")
    explorer = quality.get("explorer") or {}
    mix = pd.DataFrame(explorer.get("fit_mix") or [])
    categories = pd.DataFrame(explorer.get("categories") or [])
    retailers = sorted(mix["Retailer"].unique()) if "Retailer" in mix.columns else []
    if "retailer" in mix.columns:
        retailers = sorted(mix["retailer"].unique())
    choice = st.selectbox("Retailer", retailers or ["Rent the Runway"])
    if not mix.empty:
        column = "retailer" if "retailer" in mix.columns else "Retailer"
        shown = mix[mix[column].eq(choice)]
        st.dataframe(shown, hide_index=True, use_container_width=True)
    if not categories.empty:
        column = "retailer" if "retailer" in categories.columns else "Retailer"
        st.dataframe(categories[categories[column].eq(choice)], hide_index=True, use_container_width=True)


def _models(metrics: dict) -> None:
    st.header("Models")
    st.write(
        "Three models on the held-out test split: a majority baseline, a calibrated logistic regression, "
        "and a calibrated LightGBM. The chosen model is the lowest validation log loss after calibration."
    )
    rows = []
    for name in ("majority", "logistic", "lightgbm"):
        row = metrics["test"][name]
        rows.append(
            {
                "Model": name,
                "Log loss": row["log_loss"],
                "Accuracy": row["accuracy"],
                "Macro F1": row["macro_f1"],
                "Chosen": "Yes" if name == metrics["chosen_model"] else "No",
            }
        )
    frame = pd.DataFrame(rows)
    st.dataframe(frame, hide_index=True, use_container_width=True)
    figure = go.Figure(go.Bar(x=frame["Model"], y=frame["Log loss"], marker_color=NAVY))
    figure.update_layout(yaxis_title="Test log loss", xaxis_title="Model")
    st.plotly_chart(_chart(figure), use_container_width=True)


def _confusion(report: dict) -> None:
    st.header("Confusion matrix")
    st.write(
        "Rows are the true class. Columns are the predicted class. "
        "The cell text is the count. The color is that count divided by the row total."
    )
    labels = list(report["classes"])
    for name in ("majority", "logistic", "lightgbm"):
        block = report["models"][name]
        st.subheader(name)
        st.plotly_chart(confusion_figure(block["matrix"], labels), use_container_width=True)
        scores = pd.DataFrame(block["per_class"]).T
        st.dataframe(scores, use_container_width=True)


def _importance(report: dict) -> None:
    st.header("Feature importance")
    st.write(
        f"Permutation importance for {report['model']}: the increase in test log loss when the feature is shuffled."
    )
    frame = pd.DataFrame(report["top"])
    figure = go.Figure(go.Bar(x=frame["log_loss_increase"], y=frame["feature"], orientation="h", marker_color=NAVY))
    figure.update_layout(xaxis_title="Increase in log loss", yaxis_title="Feature", yaxis=dict(autorange="reversed"))
    st.plotly_chart(_chart(figure), use_container_width=True)


def _assumptions() -> dict:
    st.header("Assumptions")
    st.markdown(f"<p class='assumption'>{ASSUMPTION_LABEL}</p>", unsafe_allow_html=True)
    st.write("Edit the knobs. The dollar line uses the formula under the design mock.")
    defaults = default_assumptions()
    cost = st.number_input("Cost per return ($)", min_value=0.0, value=float(defaults["cost_per_return"]), step=1.0)
    follow = st.number_input("Follow rate", min_value=0.0, max_value=1.0, value=float(defaults["follow_rate"]), step=0.05)
    orders = st.number_input("Order volume", min_value=0.0, value=float(defaults["orders"]), step=1000.0)
    price = st.number_input("Average item price ($)", min_value=0.0, value=float(defaults["average_item_price"]), step=1.0)
    lost = st.number_input("Lost-sale share", min_value=0.0, max_value=1.0, value=float(defaults["lost_sale_share"]), step=0.05)
    return {
        "cost_per_return": float(cost),
        "follow_rate": float(follow),
        "orders": float(orders),
        "average_item_price": float(price),
        "lost_sale_share": float(lost),
    }


def _replay(facts: dict) -> None:
    st.header("A/B/C design mock")
    st.markdown(f"<div class='banner'>{facts['banner']}</div>", unsafe_allow_html=True)
    st.write(
        "The 39,080 held-out rows are replayed with the calibrated probabilities. "
        "A is no warning. B warns from logistic. C warns from LightGBM. "
        f"A warning fires when P(small) + P(large) is at least {facts['threshold']:.2f}."
    )
    rows = []
    for name in ("A", "B", "C"):
        arm = facts["arms"][name]
        rows.append(
            {
                "Group": name,
                PROXY_LABEL: arm["proxy_return_rate"],
                "Wilson low": arm["wilson_low"],
                "Wilson high": arm["wilson_high"],
                "Warning share": arm["warning_rate"],
                "False-alarm share": arm["false_alarm_rate"],
                "Net savings ($)": arm["savings"],
            }
        )
    frame = pd.DataFrame(rows)
    st.dataframe(frame, hide_index=True, use_container_width=True)
    figure = go.Figure()
    figure.add_bar(
        x=frame["Group"],
        y=frame[PROXY_LABEL],
        error_y=dict(
            type="data",
            array=(frame["Wilson high"] - frame[PROXY_LABEL]).tolist(),
            arrayminus=(frame[PROXY_LABEL] - frame["Wilson low"]).tolist(),
        ),
        marker_color=NAVY,
    )
    figure.update_layout(yaxis_tickformat=".1%", yaxis_title=PROXY_LABEL, xaxis_title="Group")
    st.plotly_chart(_chart(figure), use_container_width=True)
    st.write(FORMULA)
    st.write(
        f"Shoppers per arm to detect 2 points: {facts['shoppers_per_arm_for_2_points']:,}."
    )


def _recommendation(facts: dict) -> None:
    st.header("Recommendation")
    best = max(("B", "C"), key=lambda name: facts["arms"][name]["savings"])
    gap = facts["rating_gap"]
    gap_text = f"{gap:.2f} rating points" if isinstance(gap, float) else "unavailable"
    st.write(
        f"At the knobs on this page, group {best} has the higher net savings, "
        f"{facts['arms'][best]['savings']:,.0f} dollars. "
        f"Group A {PROXY_LABEL} is {_percent(facts['arms']['A']['proxy_return_rate'])}. "
        f"Group {best} is {_percent(facts['arms'][best]['proxy_return_rate'])}. "
        f"{facts['banner']}. "
        f"Satisfaction is only the Rent the Runway rating gap between fit and bad-fit reviews: {gap_text}."
    )


def _agent(facts: dict) -> None:
    st.header("Agent")
    st.write("The reply is grounded only in the numbers on this page. Press Enter or Ask.")
    if "agent_question" not in st.session_state:
        st.session_state.agent_question = "What is the proxy return rate for each group?"
    with st.form("agent_question_form"):
        st.text_input("Question", key="agent_question")
        st.form_submit_button("Ask")
    question = str(st.session_state.get("agent_question") or "")
    st.session_state.agent_answer = grounded_reply(question, facts)
    st.write(st.session_state.agent_answer)


main()
