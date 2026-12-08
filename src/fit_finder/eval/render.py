"""Write the model card, the eval report, and the resume bullets from JSON.

The prose around the numbers is fixed. The numbers are formatted from
`docs/metrics/*.json`, which the training script writes.
"""

from __future__ import annotations

import json
from pathlib import Path

from fit_finder.events.replay import PROXY_LABEL


def _load(path: Path) -> dict:
    return json.loads(path.read_text())


def _fmt(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}"


def render_model_card(metrics: dict, confusion: dict, importance: dict) -> str:
    chosen = metrics["chosen_model"]
    test = metrics["test"]
    lines = [
        "# Model card",
        "",
        "The model predicts the fit feedback a reviewer left: small, fit, or large.",
        "It does not predict a return. A bad-fit review (small or large) is only a",
        f"{PROXY_LABEL}.",
        "",
        f"Chosen model: **{chosen}**.",
        f"Selection rule: {metrics['selection_rule']}.",
        "",
        "Split counts (reviews):",
        "",
        f"- Train: {metrics['split_counts']['train']}",
        f"- Validation (calibration): {metrics['split_counts']['val']}",
        f"- Test: {metrics['split_counts']['test']}",
        "",
        "Test metrics. Log loss uses the natural log and the three-class probability vector.",
        "",
        "| Model | Log loss | Accuracy | Macro F1 | ECE |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in ("majority", "logistic", "lightgbm"):
        row = test[name]
        lines.append(
            f"| {name} | {_fmt(row['log_loss'], 4)} | {_fmt(row['accuracy'], 4)} | "
            f"{_fmt(row['macro_f1'], 4)} | {_fmt(row['ece'], 4)} |"
        )
    majority = confusion["models"]["majority"]["per_class"]
    top = importance["top"][0]
    lines += [
        "",
        f"Each confusion matrix totals {confusion['models'][chosen]['n']} test rows.",
        f"The majority baseline's small recall is {majority['small']['recall']:.0f} "
        f"and its large recall is {majority['large']['recall']:.0f}, because it predicts the common class.",
        "",
        f"Permutation importance (increase in log loss) for {importance['model']} "
        f"puts {top['feature']} first, at {_fmt(top['log_loss_increase'], 4)}.",
        "",
        "Per-category accuracy for the chosen model, largest test categories first.",
        "",
        "| Category | n | Accuracy |",
        "|---|---:|---:|",
    ]
    for row in metrics["per_category"]:
        lines.append(f"| {row['category']} | {row['n']} | {_fmt(row['accuracy'], 4)} |")
    lines += [
        "",
        "Calibration is Platt scaling on the validation split (`CalibratedClassifierCV` with a frozen estimator).",
        "The majority baseline is not calibrated further. Its probabilities are the training class mix.",
        "",
        "Features are measurements, the ordered size, category, and history rates computed from training rows only.",
        "The training-time item median fit size leaves the current row out, the same way the user and item rates do.",
        "Review text, reviewer name, length, and quality are not inputs.",
        "",
    ]
    return "\n".join(lines)


def render_eval_report(metrics: dict, replay_summary: dict, quality: dict) -> str:
    chosen = metrics["chosen_model"]
    test = metrics["test"][chosen]
    arms = replay_summary["arms"]
    gap = quality["rating_gap"]
    lines = [
        "# Eval report",
        "",
        "Held-out fit metrics come from the public UCSD reviews.",
        f"The warning readout is a design mock on those same test rows. It is not live traffic.",
        f"Rates in that mock are the {PROXY_LABEL}.",
        "",
        "## Held-out fit model",
        "",
        f"Chosen model `{chosen}` test log loss {_fmt(test['log_loss'], 4)}, "
        f"accuracy {_fmt(test['accuracy'], 4)}, macro F1 {_fmt(test['macro_f1'], 4)}, "
        f"ECE {_fmt(test['ece'], 4)}.",
        f"Majority baseline test log loss {_fmt(metrics['test']['majority']['log_loss'], 4)} "
        f"and accuracy {_fmt(metrics['test']['majority']['accuracy'], 4)}.",
        "",
        "## Design mock",
        "",
        "Design mock, not live traffic.",
        "",
        f"Threshold: {_fmt(replay_summary['threshold'], 2)}.",
    ]
    for name in ("A", "B", "C"):
        arm = arms[name]
        lines.append(
            f"Group {name} {PROXY_LABEL}: {_fmt(arm['proxy_return_rate'], 4)} "
            f"(Wilson 95% {_fmt(arm['wilson_low'], 4)} to {_fmt(arm['wilson_high'], 4)})."
        )
    lines += [
        f"Group B net savings at the default assumptions: {_fmt(replay_summary['savings']['B'], 2)}.",
        f"Group C net savings at the default assumptions: {_fmt(replay_summary['savings']['C'], 2)}.",
        f"Shoppers per arm to detect 2 points: {replay_summary['shoppers_per_arm_for_2_points']}.",
        replay_summary["formula"],
        "",
        "## Satisfaction",
        "",
        "Satisfaction uses only the Rent the Runway rating gap between fit and bad-fit reviews.",
        f"Fit mean {_fmt(gap['fit_mean_rating'], 3)}, bad-fit mean {_fmt(gap['bad_fit_mean_rating'], 3)}, "
        f"gap {_fmt(gap['gap'], 3)}.",
        "",
    ]
    return "\n".join(lines)


def render_resume(metrics: dict, replay_summary: dict) -> str:
    chosen = metrics["chosen_model"]
    test = metrics["test"][chosen]
    majority = metrics["test"]["majority"]
    n = sum(metrics["split_counts"].values())
    arms = replay_summary["arms"]
    return "\n".join(
        [
            "# Resume bullets",
            "",
            "Plain wording for a product, program, or analytics resume. These describe a public portfolio prototype. They do not describe a launched product or real shoppers.",
            "",
            f"- Built a fit-feedback model on the public UCSD Rent the Runway and ModCloth reviews ({n:,} reviews in the train, validation, and test splits). Compared a majority baseline, a calibrated logistic regression, and a calibrated LightGBM. On the held-out test split the chosen model ({chosen}) had log loss {_fmt(test['log_loss'], 3)} and accuracy {_fmt(test['accuracy'], 3)}, against a baseline log loss of {_fmt(majority['log_loss'], 3)} and accuracy of {_fmt(majority['accuracy'], 3)}.",
            f"- Replayed the {replay_summary['n']:,} held-out reviews as a three-arm design mock. Group A sends no warning. Group B warns from the logistic model and group C from LightGBM when P(small)+P(large) is at least {_fmt(replay_summary['threshold'], 2)}. The {PROXY_LABEL} was {_fmt(arms['A']['proxy_return_rate'], 3)} with no warning, {_fmt(arms['B']['proxy_return_rate'], 3)} for logistic warnings, and {_fmt(arms['C']['proxy_return_rate'], 3)} for LightGBM warnings. Dollar figures use assumed knobs, not a cost from the datasets.",
            "- Shipped the model behind a local FastAPI service and a one-page Streamlit readout. The page states the question, the data-quality gaps, the models, the confusion matrices, permutation importance, the assumptions, and the design mock.",
            "- Wrote the Power BI extracts from the held-out scores and the design-mock arms. A free license cannot publish the report, so the public artifact is the CSV extracts.",
            "",
            "Do not shorten these into a claim that the prototype served customers or cut returns in production.",
            "",
        ]
    )


def write_all(metrics_dir: Path, docs_dir: Path) -> None:
    metrics = _load(metrics_dir / "size_model.json")
    confusion = _load(metrics_dir / "confusion.json")
    importance = _load(metrics_dir / "importance.json")
    replay_summary = _load(metrics_dir / "replay.json")
    quality = _load(metrics_dir / "data_quality.json")
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "MODEL_CARD.md").write_text(render_model_card(metrics, confusion, importance))
    (docs_dir / "EVAL_REPORT.md").write_text(render_eval_report(metrics, replay_summary, quality))
    (docs_dir / "RESUME_BULLETS.md").write_text(render_resume(metrics, replay_summary))
