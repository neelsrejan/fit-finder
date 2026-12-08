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
