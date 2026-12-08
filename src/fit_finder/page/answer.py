"""Answer a retailer question from the numbers already on the page.

No model call. A number that is not in the readout is not in the reply.
"""

from __future__ import annotations

import re


def _pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def _money(value: float) -> str:
    return f"${value:,.0f}"


def _arm_sentence(facts: dict, name: str) -> str:
    arm = facts["arms"][name]
    return (
        f"Group {name} {facts['label']} is {_pct(arm['proxy_return_rate'])} "
        f"(Wilson 95% {_pct(arm['wilson_low'])} to {_pct(arm['wilson_high'])})."
    )


def answer(question: str, facts: dict) -> str:
    text = (question or "").strip()
    lowered = text.lower()
    parts: list[str] = []
    if re.search(r"\b(log loss|accuracy|model|logistic|lightgbm|majority|baseline)\b", lowered):
        chosen = facts["chosen_model"]
        row = facts["test"][chosen]
        parts.append(
            f"The chosen model is {chosen}, selected by lowest validation log loss after calibration. "
            f"On the test split its log loss is {row['log_loss']:.4f} and its accuracy is {row['accuracy']:.4f}."
        )
        for name in ("majority", "logistic", "lightgbm"):
            metric = facts["test"][name]
            parts.append(f"{name} test log loss {metric['log_loss']:.4f}, accuracy {metric['accuracy']:.4f}.")
    if re.search(r"\b(confusion|precision|recall|f1)\b", lowered):
        majority = facts["confusion"]["models"]["majority"]["per_class"]
        parts.append(
            "The majority baseline predicts the common class for every test row, "
            f"so small recall is {majority['small']['recall']:.0f} and large recall is {majority['large']['recall']:.0f}."
        )
    if re.search(r"\b(importance|feature|permutation)\b", lowered):
        top = facts["importance"][0]
        parts.append(
            f"Permutation importance for {facts['chosen_model']} ranks {top['feature']} first, "
            f"with a log loss increase of {top['log_loss_increase']:.4f}."
        )
    if re.search(r"\b(missing|quality|modcloth|rent)\b", lowered):
        gap = facts["rating_gap"]
        parts.append(
            "Missing shares are split by Rent the Runway and ModCloth on the data-quality panel. "
            f"Satisfaction uses only the Rent the Runway rating gap of {gap:.2f} "
            "between fit reviews and bad-fit reviews."
            if isinstance(gap, float)
            else "Missing shares are split by Rent the Runway and ModCloth on the data-quality panel."
        )
    if re.search(r"\b(sav|dollar|cost|assumption|follow)\b", lowered):
        parts.append(facts["formula"] + ".")
        for name in ("B", "C"):
            parts.append(f"At the knobs on the page, group {name} net savings are {_money(facts['arms'][name]['savings'])}.")
        parts.append("Those knobs are labeled assumption/placeholder, not measured.")
    if re.search(r"\b(power|shoppers per arm|sample size)\b", lowered):
        parts.append(
            f"Shoppers per arm to detect a 2 point drop from group A: {facts['shoppers_per_arm_for_2_points']:,}."
        )
    if re.search(r"\b(proxy|warning|threshold|group|arm|replay|return)\b", lowered) or not parts:
        parts.append(facts["banner"] + ".")
        parts.append(_arm_sentence(facts, "A"))
        parts.append(_arm_sentence(facts, "B"))
        parts.append(_arm_sentence(facts, "C"))
        parts.append(
            f"The threshold on the page is {facts['threshold']:.2f}. "
            f"Group A is the test-set bad-fit share because that arm sends no warning."
        )
    parts.append("This reply uses only the numbers on this page.")
    return " ".join(parts)
