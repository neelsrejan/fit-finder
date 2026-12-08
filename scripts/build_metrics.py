"""Train on the local UCSD parquet, then write every generated number.

Expects data/processed/reviews.parquet. Run `python -m fit_finder.data.pipeline`
first.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from fit_finder.analytics.export import build_extracts
from fit_finder.data.clean import clean_directory, write_parquet
from fit_finder.data.download import download_all
from fit_finder.data.quality import explorer_tables, missing_shares, rating_gap
from fit_finder.eval.render import write_all
from fit_finder.events.replay import replay, scores_from_test
from fit_finder.events.savings import FORMULA, net_savings
from fit_finder.model.baselines import CLASSES
from fit_finder.model.train import (
    bundle_from_result,
    heldout_scores,
    public_metrics,
    save_bundle,
    train_models,
    write_metrics,
)
from fit_finder.page.load import default_assumptions

ROOT = Path(__file__).resolve().parents[1]


def ensure_parquet(root: Path) -> Path:
    processed = root / "data" / "processed" / "reviews.parquet"
    if processed.exists():
        return processed
    raw = root / "data" / "raw"
    download_all(raw)
    frame = clean_directory(raw)
    write_parquet(frame, processed)
    from fit_finder.data.pipeline import _profile, write_profile

    write_profile(root, _profile(frame))
    return processed


def _replay_summary(result: dict, assumptions: dict) -> tuple[dict, pd.DataFrame]:
    scores = scores_from_test(
        result["test_frame"],
        result["test_proba_all"]["logistic"],
        result["test_proba_all"]["lightgbm"],
        CLASSES,
    )
    played = replay(scores, 0.5)
    rate_a = played["arms"]["A"]["proxy_return_rate"]
    savings = {"A": 0.0}
    for name in ("B", "C"):
        arm = played["arms"][name]
        savings[name] = net_savings(
            assumptions["orders"],
            rate_a,
            arm["proxy_return_rate"],
            assumptions["follow_rate"],
            assumptions["cost_per_return"],
            arm["false_alarm_rate"],
            assumptions["lost_sale_share"],
            assumptions["average_item_price"],
        )
    played["savings"] = savings
    played["assumptions"] = assumptions
    played["formula"] = FORMULA
    return played, scores


def main() -> None:
    root = ROOT
    parquet = ensure_parquet(root)
    frame = pd.read_parquet(parquet)
    result = train_models(frame)
    metrics = public_metrics(result)
    metrics_dir = root / "docs" / "metrics"
    write_metrics(metrics, metrics_dir / "size_model.json")
    save_bundle(bundle_from_result(result), root / "models" / "size_model.joblib")
    write_metrics(
        {"classes": list(CLASSES), "models": result["confusion"]},
        metrics_dir / "confusion.json",
    )
    write_metrics(
        {"model": result["chosen_model"], "scoring": "increase in log loss", "top": result["importance"]},
        metrics_dir / "importance.json",
    )
    quality = missing_shares(frame)
    quality["rating_gap"] = rating_gap(frame)
    quality["explorer"] = explorer_tables(frame)
    write_metrics(quality, metrics_dir / "data_quality.json")
    assumptions = default_assumptions()
    summary, replay_scores = _replay_summary(result, assumptions)
    write_metrics(summary, metrics_dir / "replay.json")
    replay_scores.to_csv(metrics_dir / "replay_scores.csv", index=False)
    score_path = metrics_dir / "heldout_scores.csv"
    heldout_scores(result).to_csv(score_path, index=False)
    build_extracts(root / "analytics" / "extracts", score_path, summary)
    write_all(metrics_dir, root / "docs")
    chosen = metrics["chosen_model"]
    print(json.dumps({"chosen": chosen, "test": metrics["test"][chosen], "replay": summary["arms"]}, indent=2))


if __name__ == "__main__":
    main()
