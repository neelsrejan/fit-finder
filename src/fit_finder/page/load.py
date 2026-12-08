"""Read the committed page numbers. The app does not retrain on open."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from fit_finder.events.replay import replay
from fit_finder.events.savings import (
    AVERAGE_ITEM_PRICE,
    COST_PER_RETURN,
    FOLLOW_RATE,
    FORMULA,
    LOST_SALE_SHARE,
    ORDER_VOLUME,
    net_savings,
)


def _read(path: Path) -> dict:
    return json.loads(path.read_text())


def load_bundle(root: Path) -> dict:
    metrics_dir = root / "docs" / "metrics"
    return {
        "metrics": _read(metrics_dir / "size_model.json"),
        "confusion": _read(metrics_dir / "confusion.json"),
        "importance": _read(metrics_dir / "importance.json"),
        "quality": _read(metrics_dir / "data_quality.json"),
        "scores": pd.read_csv(metrics_dir / "replay_scores.csv"),
    }


def readout(bundle: dict, threshold: float, assumptions: dict) -> dict:
    """Numbers on the page at the current slider and assumption knobs."""
    played = replay(bundle["scores"], threshold)
    metrics = bundle["metrics"]
    chosen = metrics["chosen_model"]
    arms = {}
    rate_a = played["arms"]["A"]["proxy_return_rate"]
    for name, arm in played["arms"].items():
        saved = 0.0 if name == "A" else net_savings(
            assumptions["orders"],
            rate_a,
            arm["proxy_return_rate"],
            assumptions["follow_rate"],
            assumptions["cost_per_return"],
            arm["false_alarm_rate"],
            assumptions["lost_sale_share"],
            assumptions["average_item_price"],
        )
        arms[name] = {**arm, "savings": saved}
    gap = bundle["quality"].get("rating_gap") or {}
    return {
        "banner": played["banner"],
        "label": played["label"],
        "formula": FORMULA,
        "threshold": played["threshold"],
        "n": played["n"],
        "shoppers_per_arm_for_2_points": played["shoppers_per_arm_for_2_points"],
        "chosen_model": chosen,
        "test": metrics["test"],
        "validation": metrics["validation"],
        "split_counts": metrics["split_counts"],
        "arms": arms,
        "confusion": bundle["confusion"],
        "importance": bundle["importance"]["top"],
        "quality": bundle["quality"],
        "rating_gap": gap.get("gap"),
        "fit_mean_rating": gap.get("fit_mean_rating"),
        "bad_fit_mean_rating": gap.get("bad_fit_mean_rating"),
        "assumptions": assumptions,
    }


def default_assumptions() -> dict:
    return {
        "cost_per_return": COST_PER_RETURN,
        "follow_rate": FOLLOW_RATE,
        "orders": float(ORDER_VOLUME),
        "average_item_price": AVERAGE_ITEM_PRICE,
        "lost_sale_share": LOST_SALE_SHARE,
    }
