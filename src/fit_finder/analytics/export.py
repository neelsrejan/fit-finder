"""Extracts for the Power BI report.

`fact_model_score` is a sample of held-out predictions.
`fact_arm` is the design mock on those same test rows, not live traffic.
The dollar column uses the assumption knobs, which are labeled in `assumptions.csv`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from fit_finder.events.replay import PROXY_LABEL
from fit_finder.events.savings import ASSUMPTION_LABEL


def build_extracts(out_dir: Path, score_path: Path | None, replay_summary: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    categories: set[str] = set()
    if score_path and score_path.exists():
        scores = pd.read_csv(score_path) if score_path.suffix == ".csv" else pd.read_parquet(score_path)
        scores.to_csv(out_dir / "fact_model_score.csv", index=False)
        categories.update(scores["category"].astype(str))
    arms = []
    for name in ("A", "B", "C"):
        arm = replay_summary["arms"][name]
        arms.append(
            {
                "arm": name,
                "proxy_return_rate": arm["proxy_return_rate"],
                "wilson_low": arm["wilson_low"],
                "wilson_high": arm["wilson_high"],
                "warning_rate": arm["warning_rate"],
                "false_alarm_rate": arm["false_alarm_rate"],
                "net_savings": replay_summary["savings"].get(name, 0.0),
                "design_mock": True,
                "label": PROXY_LABEL,
            }
        )
    pd.DataFrame(arms).to_csv(out_dir / "fact_arm.csv", index=False)
    pd.DataFrame(
        {
            "arm": ["A", "B", "C"],
            "arm_label": ["No warning", "Logistic warnings", "LightGBM warnings"],
        }
    ).to_csv(out_dir / "dim_arm.csv", index=False)
    pd.DataFrame({"category": sorted(categories)}).to_csv(out_dir / "dim_category.csv", index=False)
    assumptions = replay_summary["assumptions"]
    pd.DataFrame(
        [
            {"parameter": key, "value": value, "note": ASSUMPTION_LABEL}
            for key, value in assumptions.items()
        ]
    ).to_csv(out_dir / "assumptions.csv", index=False)
    summary = {
        "design_mock": True,
        "banner": replay_summary["banner"],
        "label": PROXY_LABEL,
        "threshold": replay_summary["threshold"],
        "n": replay_summary["n"],
        "proxy_return_rate_a": replay_summary["arms"]["A"]["proxy_return_rate"],
        "proxy_return_rate_b": replay_summary["arms"]["B"]["proxy_return_rate"],
        "proxy_return_rate_c": replay_summary["arms"]["C"]["proxy_return_rate"],
        "savings_b": replay_summary["savings"]["B"],
        "savings_c": replay_summary["savings"]["C"],
        "shoppers_per_arm_for_2_points": replay_summary["shoppers_per_arm_for_2_points"],
        "model_score_rows": int(len(scores)) if score_path and score_path.exists() else 0,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for stale in ("fact_shopper.csv", "fact_event.csv", "dim_date.csv"):
        path = out_dir / stale
        if path.exists():
            path.unlink()
    return summary
