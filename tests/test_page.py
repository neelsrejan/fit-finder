"""The retailer page: proxy wording, the replay, the formula, and the held-out checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest

from fit_finder.data.synthetic import make_reviews
from fit_finder.events.replay import replay
from fit_finder.events.savings import FORMULA, net_savings
from fit_finder.model.features import add_features, item_reference
from fit_finder.model.split import assign_split
from fit_finder.page.answer import answer
from fit_finder.page.load import default_assumptions, readout
from fit_finder.page.walk import (
    build_sections,
    close_enough,
    matches_insight,
    metric,
    money,
    precise,
    rate,
    section_reply,
)

ROOT = Path(__file__).resolve().parents[1]
PROXY = "proxy return rate (bad-fit reviews: small or large)"


def _text_files():
    found = []
    for path in [ROOT / "README.md", ROOT / "PRD.md", ROOT / "streamlit_app.py"]:
        found.append(path)
    for folder in (ROOT / "docs", ROOT / "analytics", ROOT / "app"):
        for path in folder.rglob("*"):
            if path.suffix.lower() in {".md", ".py", ".dax"} and "site" not in path.parts:
                found.append(path)
    return found


def test_return_rate_always_has_the_proxy_qualifier():
    bare = re.compile(r"return\s+rates?", re.IGNORECASE)
    qualified = re.compile(r"proxy\s+return\s+rates?", re.IGNORECASE)
    offenders = []
    for path in _text_files():
        stripped = qualified.sub("", path.read_text())
        if bare.search(stripped):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_src_and_the_app_do_not_name_the_archived_size_call():
    banned = ("recommended_size", "H&M")
    offenders = []
    for folder in (ROOT / "src", ROOT / "app"):
        for path in folder.rglob("*"):
            if path.suffix.lower() not in {".py", ".md", ".json"}:
                continue
            text = path.read_text()
            for token in banned:
                if token in text:
                    offenders.append(f"{path.relative_to(ROOT)}:{token}")
    assert offenders == []


def test_item_median_on_the_training_rows_is_leave_one_out():
    frame = pd.DataFrame(
        {
            "source": ["renttherunway"] * 3,
            "user_id": ["u1", "u2", "u3"],
            "item_id": ["item"] * 3,
            "category": ["dress"] * 3,
            "size_index": [2.0, 4.0, 10.0],
            "fit": ["fit", "fit", "fit"],
            "height_in": [60, 62, 64],
            "weight_lbs": [100, 110, 120],
            "age": [20, 21, 22],
            "bust_band": [32, 34, 36],
            "cup": ["b", "b", "b"],
            "body_type": ["athletic", "athletic", "athletic"],
            "rented_for": ["other", "other", "other"],
            "rating": [10, 10, 8],
            "review_date": ["2020-01-01", "2020-01-02", "2020-01-03"],
            "row_id": [1, 2, 3],
            "size_raw": ["2", "4", "10"],
        }
    )
    frame["split"] = "train"
    reference = item_reference(frame)
    featured = add_features(frame, frame, reference, leave_one_out=True)
    # Full median is 4. Leaving 10 out leaves 2 and 4, whose median is 3.
    assert featured.loc[featured["size_index"].eq(10), "item_median_fit_size"].iloc[0] == pytest.approx(3)
    assert featured.loc[featured["size_index"].eq(4), "item_median_fit_size"].iloc[0] == pytest.approx(6)


def test_savings_formula_matches_the_page():
    assert "orders" in FORMULA and "false-alarm share" in FORMULA
    assert net_savings(100_000, 0.28, 0.20, 0.35, 20, 0.10, 0.10, 100) == pytest.approx(
        100_000 * (0.28 - 0.20) * 0.35 * 20 - 100_000 * 0.10 * 0.35 * 0.10 * 100
    )


def test_group_a_matches_the_held_out_bad_fit_share():
    scores = pd.read_csv(ROOT / "docs" / "metrics" / "replay_scores.csv")
    played = replay(scores, 0.5)
    share = float(scores["bad_fit"].mean())
    assert played["n"] == 39080
    assert played["arms"]["A"]["proxy_return_rate"] == pytest.approx(share)
    assert abs(played["arms"]["A"]["proxy_return_rate"] - 0.28) < 0.01
    confusion = json.loads((ROOT / "docs" / "metrics" / "confusion.json").read_text())
    for name, block in confusion["models"].items():
        assert block["n"] == 39080, name
    majority = confusion["models"]["majority"]["per_class"]
    assert majority["small"]["recall"] == 0
    assert majority["large"]["recall"] == 0
    importance = json.loads((ROOT / "docs" / "metrics" / "importance.json").read_text())
    assert len(importance["top"]) == 15
    assert importance["scoring"] == "increase in log loss"


def test_two_questions_get_different_answers_from_the_fallback_and_the_model():
    from fit_finder.page.answer import answer, grounded_reply

    facts = {
        "label": PROXY,
        "banner": "Design mock, not live traffic",
        "threshold": 0.5,
        "chosen_model": "logistic",
        "shoppers_per_arm_for_2_points": 7768,
        "formula": "savings = orders × (proxy rate A − proxy rate arm) × follow rate × cost per return",
        "rating_gap": 0.82,
        "test": {
            "logistic": {"log_loss": 0.6923, "accuracy": 0.7286},
            "majority": {"log_loss": 0.7904, "accuracy": 0.718},
            "lightgbm": {"log_loss": 0.6981, "accuracy": 0.7201},
        },
        "confusion": {"models": {"majority": {"per_class": {"small": {"recall": 0}, "large": {"recall": 0}}}}},
        "importance": [{"feature": "item_p_large", "log_loss_increase": 0.0654}],
        "arms": {
            "A": {"proxy_return_rate": 0.282, "wilson_low": 0.278, "wilson_high": 0.287, "savings": 0.0},
            "B": {"proxy_return_rate": 0.253, "wilson_low": 0.249, "wilson_high": 0.258, "savings": 14258.0},
            "C": {"proxy_return_rate": 0.270, "wilson_low": 0.266, "wilson_high": 0.275, "savings": 4173.0},
        },
    }
    warnings = answer("Should we turn on fit warnings?", facts)
    rates = answer("What is the proxy return rate for each group?", facts)
    assert warnings != rates
    assert "Turn on fit warnings" in warnings
    assert "logistic" in warnings
    assert "$14,258" in warnings
    assert "Group A" in rates and "Group B" in rates and "Group C" in rates
    assert "Turn on fit warnings" not in rates
    assert PROXY in warnings and PROXY in rates

    def complete(question, page):
        if "warn" in question.lower():
            return f"Yes. Turn on fit warnings for group B. {page['label']}."
        return f"The chosen model is {page['chosen_model']}. {page['label']}."

    warned = grounded_reply("Should we turn on fit warnings?", facts, complete=complete)
    modeled = grounded_reply("What is the test log loss?", facts, complete=complete)
    assert warned != modeled
    assert "Turn on fit warnings for group B" in warned
    assert "chosen model is logistic" in modeled
    invented = grounded_reply(
        "Should we turn on fit warnings?",
        facts,
        complete=lambda _question, page: f"Savings are $9,999,999. {page['label']}.",
    )
    assert invented == warnings


def test_confusion_heatmap_colors_by_row_share_and_prints_counts():
    from fit_finder.page.charts import confusion_figure

    figure = confusion_figure([[0, 4, 0], [1, 3, 0], [0, 0, 2]], ["small", "fit", "large"])
    heat = figure.data[0]
    assert heat.text[0][1] == 4
    assert heat.z[0][1] == pytest.approx(1)
    assert heat.z[1][0] == pytest.approx(0.25)
    assert sum(heat.z[2]) == pytest.approx(1)
    assert heat.colorbar.title.text == "Row share"


def _page_facts():
    scores = pd.read_csv(ROOT / "docs" / "metrics" / "replay_scores.csv")
    bundle = {
        "metrics": json.loads((ROOT / "docs" / "metrics" / "size_model.json").read_text()),
        "confusion": json.loads((ROOT / "docs" / "metrics" / "confusion.json").read_text()),
        "importance": json.loads((ROOT / "docs" / "metrics" / "importance.json").read_text()),
        "quality": json.loads((ROOT / "docs" / "metrics" / "data_quality.json").read_text()),
        "scores": scores,
    }
    return readout(bundle, 0.5, default_assumptions())


def _visible(app) -> str:
    chunks = []
    for block in (app.markdown, app.header, app.subheader, app.text, app.button):
        for item in block:
            chunks.append(str(getattr(item, "value", None) or getattr(item, "label", None) or ""))
    return "\n".join(chunks)


def test_numbers_are_formatted_and_later_sections_stay_in_the_reply_scope():
    assert money(14257.932446) == "$14,258"
    assert rate(0.25342886) == "25.3%"
    assert rate(1.0) == "100%"
    assert rate(0.35) == "35%"
    assert metric(0.6923159576393992) == "0.69"
    assert metric(0.7903777431110773) == "0.79"
    assert metric(0.06540683469460577) == "0.07"
    assert precise(0.6923159576393992) == "0.6923"
    facts = _page_facts()
    sections = build_sections(facts)
    assert [section.title for section in sections] == [
        "Data quality",
        "Data explorer",
        "Models",
        "Confusion matrix",
        "Feature importance",
        "Assumptions",
        "A/B/C design mock",
        "Recommendation",
    ]
    rollout = sections[-1]
    assert rollout.final
    assert "$14,258" in rollout.insight
    assert "$4,173" in rollout.insight
    assert "25.3%" in rollout.insight
    assert "28.2%" in rollout.insight
    assert "Roll out the group B fit warning" in rollout.insight
    blob = []
    for section in sections:
        blob.extend([section.intro, section.how, section.insight])
        blob.append(section_reply("What is the weather today?", section.id, facts))
        blob.append(section_reply("What should we roll out?", section.id, facts))
        if not section.final:
            for token in section.all_of + section.any_of:
                if re.fullmatch(r"\d+(?:\.\d+)?", token):
                    assert token not in section.how
                    assert token not in section.intro
    text = "\n".join(blob)
    assert "14257.932" not in text
    assert "0.253428" not in text
    assert re.search(r"\d+\.\d{5,}", text) is None
    quality = sections[0]
    weather = section_reply("What is the weather today?", quality.id, facts)
    assert not matches_insight("What is the weather today?", weather, quality)
    assert "14,258" not in weather
    close = section_reply("Is ModCloth missing weight?", quality.id, facts)
    assert matches_insight("Is ModCloth missing weight?", close, quality)
    assert "100%" in close
    assert "100.0%" not in close
    assert "15.6%" in close
    models, confusion, importance, assumptions, replay = sections[2:7]
    assert "Logistic regression" in models.insight
    assert 'Always guess "fit"' in models.insight
    assert "0.69" in models.insight and "0.79" in models.insight
    assert "majority" not in models.insight.lower()
    assert "what the shopper actually said" in confusion.intro
    assert "what the model guessed" in confusion.intro
    assert "diagonal" in confusion.intro.lower()
    assert close_enough("majority recall for small is zero", confusion)
    assert close_enough('always guess "fit" has recall for small of 0.00', confusion)
    assert "Share of past reviews saying this item runs large" in importance.insight
    assert "0.07" in importance.insight
    assert "item_p_large" not in importance.insight
    assert close_enough("item_p_large is first", importance)
    assert close_enough("Share of past reviews saying this item runs large is first", importance)
    assert "9.3 vs 8.5, a gap of 0.8 points" in assumptions.insight
    assert "error bars (range where the true rate likely falls)" in replay.how
    assert "Wilson" not in replay.intro + replay.how
    for section in sections:
        visible = section.intro + section.how + section.insight
        for code in ("item_p_large", "item_p_small", "height_in", "weight_lbs", "Wilson"):
            assert code not in visible
    replay = sections[6]
    assert not close_enough("about 25.3 percent", replay)
    assert close_enough("group B is 25.3%", replay)
    assert matches_insight("paraphrase without the keywords", "still no", quality, judge=lambda _blob, _insight: True)
    assert not matches_insight(
        "paraphrase without the keywords",
        "still no",
        quality,
        judge=lambda _blob, _insight: (_ for _ in ()).throw(RuntimeError("down")),
    )


def test_show_me_unlocks_the_next_section_and_hides_the_rest(monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=90)
    app.run()
    assert not app.exception, app.exception
    text = _visible(app)
    assert "Data quality" in text
    assert "How to read this" in text
    assert "Data explorer" not in text
    assert "Models" not in text
    assert "Recommendation" not in text
    assert "A/B/C design mock" not in text
    assert "ModCloth is missing weight" not in text
    show = next(button for button in app.button if button.label == "Show me")
    show.click().run()
    assert not app.exception, app.exception
    opened = _visible(app)
    assert "ModCloth is missing weight" in opened
    assert "100%" in opened
    assert "100.0%" not in opened
    assert "15.6%" in opened
    assert "Data explorer" in opened
    assert "Models" not in opened
    assert "Recommendation" not in opened


def test_a_close_answer_unlocks_and_an_unrelated_question_does_not(monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=90)
    app.run()
    assert not app.exception, app.exception
    app.text_input[0].set_value("What is the weather today?")
    ask = next(button for button in app.button if button.label == "Ask")
    ask.click().run()
    assert not app.exception, app.exception
    text = _visible(app)
    assert "Data explorer" not in text
    assert "ModCloth is missing weight" not in text
    app.text_input[0].set_value("ModCloth is missing weight on 100% of reviews")
    ask = next(button for button in app.button if button.label == "Ask")
    ask.click().run()
    assert not app.exception, app.exception
    opened = _visible(app)
    assert "Data explorer" in opened
    assert "100%" in opened
    assert "100.0%" not in opened
    assert "Models" not in opened


def test_the_agent_stays_on_the_page_numbers():
    scores = pd.read_csv(ROOT / "docs" / "metrics" / "replay_scores.csv")
    bundle = {
        "metrics": json.loads((ROOT / "docs" / "metrics" / "size_model.json").read_text()),
        "confusion": json.loads((ROOT / "docs" / "metrics" / "confusion.json").read_text()),
        "importance": json.loads((ROOT / "docs" / "metrics" / "importance.json").read_text()),
        "quality": json.loads((ROOT / "docs" / "metrics" / "data_quality.json").read_text()),
        "scores": scores,
    }
    facts = readout(bundle, 0.5, default_assumptions())
    reply = answer("Suggestion group is the best case from the ml model", facts)
    assert "size 8" not in reply.lower()
    assert "Keep size" not in reply
    assert PROXY in reply
    assert "as a whole number" not in reply


def test_synthetic_split_still_assigns():
    frame = make_reviews(n_users=12, reviews_each=3, seed=1)
    split = assign_split(frame)
    assert set(split) <= {"train", "val", "test"}
