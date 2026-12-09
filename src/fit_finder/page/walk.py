"""Section copy, number formatting, and the unlock check for the walkthrough.

The next section opens when the student presses Show me, or when the
question and the reply together hit this section's keywords and numbers.
A hosted model can also say yes, and only when that call fails does the
keyword check stand alone.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from fit_finder.events.replay import PROXY_LABEL


def money(value: float) -> str:
    return f"${float(value):,.0f}"


def rate(value: float) -> str:
    return f"{float(value) * 100:.1f}%"


def metric(value: float) -> str:
    """Two to four decimal places, without a tail of zeros."""
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    if "." not in text:
        return text + ".00"
    if len(text.split(".")[1]) < 2:
        return f"{float(value):.2f}"
    return text


def count(value: float) -> str:
    return f"{int(round(float(value))):,}"


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    intro: str
    how: str
    insight: str
    all_of: tuple[str, ...]
    any_of: tuple[str, ...]
    final: bool = False


def _weight_shares(facts: dict) -> tuple[float, float]:
    by_source = facts["quality"]["by_source"]
    return (
        float(by_source["renttherunway"]["missing_share"]["weight_lbs"]),
        float(by_source["modcloth"]["missing_share"]["weight_lbs"]),
    )


def _fit_counts(facts: dict) -> dict[str, dict[str, int]]:
    totals: dict[str, dict[str, int]] = {}
    for row in facts["quality"]["explorer"]["fit_mix"]:
        totals.setdefault(row["retailer"], {})[row["fit"]] = int(row["reviews"])
    return totals


def build_sections(facts: dict) -> list[Section]:
    rtr_weight, mod_weight = _weight_shares(facts)
    losses = {name: float(facts["test"][name]["log_loss"]) for name in ("majority", "logistic", "lightgbm")}
    majority = facts["confusion"]["models"]["majority"]["per_class"]
    small_recall = float(majority["small"]["recall"])
    large_recall = float(majority["large"]["recall"])
    top = facts["importance"][0]
    cost = float(facts["assumptions"]["cost_per_return"])
    gap = facts["rating_gap"]
    gap_text = f"{float(gap):.2f}" if isinstance(gap, float) else "unavailable"
    arm_a = facts["arms"]["A"]
    arm_b = facts["arms"]["B"]
    arm_c = facts["arms"]["C"]
    label = facts["label"]
    b_points = f"{float(arm_b['proxy_return_rate']) * 100:.1f}"
    return [
        Section(
            id="quality",
            title="Data quality",
            intro=(
                "Some measurements were left blank. "
                "The missing share is the fraction of reviews where that measurement is empty."
            ),
            how=(
                "The horizontal axis lists the measurements. The vertical axis is the missing share. "
                "Navy bars are Rent the Runway and gray bars are ModCloth. "
                "Compare the two colors on the same measurement."
            ),
            insight=(
                f"ModCloth is missing weight on {rate(mod_weight)} of reviews. "
                f"Rent the Runway is missing weight on {rate(rtr_weight)}."
            ),
            all_of=("weight", "modcloth"),
            any_of=(f"{mod_weight * 100:.0f}", f"{mod_weight * 100:.1f}", f"{rtr_weight * 100:.1f}", "every"),
        ),
        Section(
            id="explorer",
            title="Data explorer",
            intro=(
                "Each review uses one fit word: small, fit, or large. "
                "Small and large mean the item did not fit."
            ),
            how=(
                "Choose a retailer. Each row is one fit word and a count of reviews. "
                "Compare the three counts."
            ),
            insight="Most reviews say fit. That word has the biggest count at both retailers.",
            all_of=("fit",),
            any_of=("most", "majority", "more"),
        ),
        Section(
            id="models",
            title="Models",
            intro=(
                "Three models guess the fit word on reviews they were not trained on. "
                "Log loss scores the probabilities: a lower score means those probabilities sit closer to the true word. "
                "Calibration means a stated chance of 70% should be right about 70% of the time."
            ),
            how=(
                "The horizontal axis names the three models. The bar height is test log loss. "
                "Compare the three heights."
            ),
            insight=(
                f"Logistic is the chosen model because its test log loss is the lowest, {metric(losses['logistic'])}, "
                f"versus {metric(losses['majority'])} for the majority model."
            ),
            all_of=("logistic", "log loss"),
            any_of=("lowest", "chosen", f"{losses['logistic']:.2f}", metric(losses["logistic"])),
        ),
        Section(
            id="confusion",
            title="Confusion matrix",
            intro=(
                "A confusion matrix lines up the true label against the label the model predicted. "
                "Recall is the share of a true label that the model caught."
            ),
            how=(
                "There are two matrices: majority and logistic. "
                "The number in a square is a count. The color is that count divided by the row total, "
                "so a darker square is a larger share of that row. Compare where the dark squares sit."
            ),
            insight=(
                f"The majority model's recall for small is {metric(small_recall)} "
                f"and for large is {metric(large_recall)}. It never catches those two labels."
            ),
            all_of=("majority", "recall", "small"),
            any_of=("0.00", "0", "zero", "never", "none"),
        ),
        Section(
            id="importance",
            title="Feature importance",
            intro=(
                "Permutation importance shuffles one input and measures how much log loss rises. "
                "A bigger rise means the model was relying on that input."
            ),
            how=(
                "Each bar is one input. The length is the increase in log loss. Compare the lengths."
            ),
            insight=(
                f"{top['feature']} is first. Shuffling it raises log loss by {metric(float(top['log_loss_increase']))}."
            ),
            all_of=(str(top["feature"]),),
            any_of=("top", "first", "highest", f"{float(top['log_loss_increase']):.3f}"),
        ),
        Section(
            id="assumptions",
            title="Assumptions",
            intro=(
                "Turning a rate into dollars needs a few knobs. "
                "An assumption is a number we chose, not a number the reviews measured."
            ),
            how=(
                "Each box is a knob you can edit. Read the note above the boxes and the starting number "
                "in Cost per return. The rating line under the boxes comes from Rent the Runway stars."
            ),
            insight=(
                f"The cost per return is {money(cost)}, and it is an assumption, not measured. "
                f"The only measured satisfaction number is the Rent the Runway rating gap of {gap_text}."
            ),
            all_of=("assumption",),
            any_of=(f"{cost:.0f}", "not measured"),
        ),
        Section(
            id="replay",
            title="A/B/C design mock",
            intro=(
                "An A/B test splits live shoppers into groups and compares what they do. "
                "This design mock instead replays reviews that already happened, so it is not live traffic. "
                "A Wilson 95% interval is a range that would contain the rate about 95 times out of 100 "
                "if the replay were repeated. A warning fires when the model's chance of small plus its "
                "chance of large is at least 0.50."
            ),
            how=(
                f"Each bar is one group's {label}. The whisker is the Wilson interval. "
                "A sends no warning, B warns from the logistic model, and C warns from LightGBM. "
                "Compare the bar heights and the whiskers."
            ),
            insight=(
                f"Group B is {rate(arm_b['proxy_return_rate'])}, lower than group A's {rate(arm_a['proxy_return_rate'])}."
            ),
            all_of=(b_points,),
            any_of=("b", "logistic"),
        ),
        Section(
            id="rollout",
            title="Recommendation",
            intro="This is the rollout decision from the charts above, using the knobs as they stand.",
            how=(
                "The first sentence is the decision. The dollar amount is net savings. "
                f"The percents compare the {label} with the group B warning and with no warning."
            ),
            insight=(
                f"Roll out the group B fit warning. At the knobs on this page its net savings are "
                f"{money(arm_b['savings'])}, compared with {money(arm_c['savings'])} for group C. "
                f"Group B {label} is {rate(arm_b['proxy_return_rate'])}, "
                f"against {rate(arm_a['proxy_return_rate'])} with no warning. {facts['banner']}."
            ),
            all_of=(),
            any_of=(),
            final=True,
        ),
    ]


def _contains(text: str, token: str) -> bool:
    norm = (text or "").lower().replace(",", "").replace("$", "")
    token_n = token.lower().replace(",", "").replace("$", "")
    if re.fullmatch(r"\d+\.\d+", token_n):
        return re.search(rf"(?<![\d.]){re.escape(token_n)}\d*", norm) is not None
    if re.fullmatch(r"\d+", token_n):
        return re.search(rf"(?<![\d.]){token_n}(?:\.0+)?(?!\d|\.)", norm) is not None
    if re.fullmatch(r"[a-z0-9_]+", token_n):
        return re.search(rf"\b{re.escape(token_n)}\b", norm) is not None
    return token_n in norm


def close_enough(text: str, section: Section) -> bool:
    if not section.all_of:
        return False
    if not all(_contains(text, token) for token in section.all_of):
        return False
    if not section.any_of:
        return True
    return any(_contains(text, token) for token in section.any_of)


def _hosted_yes(blob: str, insight: str) -> bool:
    import httpx

    from fit_finder.tour.agent import GROQ_CHAT_URL, _model_name

    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("no key")
    payload = {
        "model": _model_name(),
        "messages": [
            {
                "role": "system",
                "content": (
                    "Reply YES or NO only. YES if the student text states the same comparison "
                    "as the insight. NO if it misses that comparison."
                ),
            },
            {"role": "user", "content": f"Insight: {insight}\nStudent:\n{blob}"},
        ],
        "temperature": 0,
        "max_completion_tokens": 8,
    }
    if "qwen" in payload["model"].lower():
        payload["reasoning_effort"] = "none"
    response = httpx.post(
        GROQ_CHAT_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    content = str(response.json()["choices"][0]["message"].get("content") or "").strip().upper()
    if content.startswith("YES"):
        return True
    if content.startswith("NO"):
        return False
    raise ValueError(content)


def matches_insight(question: str, reply: str, section: Section, judge=None) -> bool:
    """True when the keyword check hits, or when an optional judge says yes."""
    if section.final:
        return False
    if close_enough(f"{question}\n{reply}", section):
        return True
    decider = judge
    if decider is None and os.environ.get("GROQ_API_KEY", "").strip():
        decider = _hosted_yes
    if decider is None:
        return False
    try:
        return bool(decider(f"{question}\n{reply}", section.insight))
    except Exception:
        return False


def _section(section_id: str, facts: dict) -> Section:
    for section in build_sections(facts):
        if section.id == section_id:
            return section
    raise KeyError(section_id)


def _blank() -> str:
    return "Type a question about the chart in this section."


def _quality_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    if re.search(r"\bweight\b", lowered) or "weight_lbs" in lowered:
        return section.insight
    features = {
        "height": "height_in",
        "age": "age",
        "bust": "bust_band",
        "cup": "cup",
        "size": "size_index",
        "body": "body_type",
        "rented": "rented_for",
        "category": "category",
    }
    for word, key in features.items():
        if re.search(rf"\b{word}\b", lowered):
            parts = []
            for block in facts["quality"]["by_source"].values():
                parts.append(f"{block['retailer']} is at {rate(block['missing_share'][key])} for {word}")
            return "Missing share for " + word + ": " + "; ".join(parts) + "."
    return (
        "This chart shows the share of reviews missing each measurement, "
        "split between Rent the Runway and ModCloth. Name a measurement."
    )


def _explorer_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    totals = _fit_counts(facts)
    if re.search(r"\b(most|majority|common|biggest|largest)\b", lowered):
        return section.insight
    for retailer, counts in totals.items():
        if retailer.lower() in lowered:
            bits = [f"{count(n)} {word}" for word, n in counts.items()]
            return f"{retailer} reviews: " + ", ".join(bits) + "."
    return "This table counts reviews labeled small, fit, or large. Compare the three counts for one retailer."


def _models_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    if re.search(r"\b(lowest|best|chosen|winner)\b", lowered) or (
        "logistic" in lowered and "log loss" in lowered
    ):
        return section.insight
    if "accuracy" in lowered:
        parts = [
            f"{name} {metric(facts['test'][name]['accuracy'])}"
            for name in ("majority", "logistic", "lightgbm")
        ]
        return "Test accuracy is " + ", ".join(parts) + ". Accuracy is the share of reviews where the top word was right."
    if "lightgbm" in lowered:
        return f"LightGBM test log loss is {metric(facts['test']['lightgbm']['log_loss'])}."
    if re.search(r"\bmajority\b", lowered):
        return f"The majority model's test log loss is {metric(facts['test']['majority']['log_loss'])}."
    if "calibrat" in lowered:
        return "Calibration means a stated chance of 70% should be right about 70% of the time."
    return (
        "This chart compares test log loss for the majority model, logistic, and LightGBM. "
        "A lower bar means the probabilities sit closer to the true word."
    )


def _confusion_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    if re.search(r"\bmajority\b", lowered) and re.search(r"\b(recall|small|large|catch|zero|never)\b", lowered):
        return section.insight
    if "logistic" in lowered and "recall" in lowered:
        per_class = facts["confusion"]["models"]["logistic"]["per_class"]
        return (
            "Logistic recall is "
            + ", ".join(f"{name} {metric(float(per_class[name]['recall']))}" for name in ("small", "fit", "large"))
            + "."
        )
    if "confusion" in lowered or "matrix" in lowered:
        return (
            "A confusion matrix lines the true label up against the predicted label. "
            "These two charts are the majority model and the logistic model."
        )
    if re.search(r"\brecall\b", lowered):
        return "Recall is the share of a true label that the model caught. The two charts are majority and logistic."
    return (
        "This section shows a confusion matrix for the majority model and one for logistic. "
        "The number in a square is a count and the color is the row share."
    )


def _importance_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    top = facts["importance"][0]
    asks_winner = bool(
        re.search(r"\b(top|first|highest|most|important|biggest|largest)\b", lowered)
        or top["feature"].lower() in lowered
        or ("which" in lowered and "feature" in lowered)
    )
    if asks_winner:
        return section.insight
    for row in facts["importance"]:
        if row["feature"].lower() in lowered:
            return f"Shuffling {row['feature']} raises log loss by {metric(float(row['log_loss_increase']))}."
    if "permutation" in lowered or "importance" in lowered:
        return (
            "Permutation importance shuffles one input and measures how much log loss rises. "
            "Compare the bar lengths."
        )
    return "This chart shows how much log loss rises when one input is shuffled. Name an input, or compare the bar lengths."


def _assumptions_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    knobs = facts["assumptions"]
    if re.search(r"\b(cost|assumption|measured|dollar)\b", lowered):
        return section.insight
    if "rating" in lowered or "gap" in lowered or "satisf" in lowered or "star" in lowered:
        gap = facts["rating_gap"]
        fit_mean = facts["fit_mean_rating"]
        bad_mean = facts["bad_fit_mean_rating"]
        if isinstance(gap, float) and isinstance(fit_mean, float) and isinstance(bad_mean, float):
            return (
                f"Rent the Runway fit reviews average {fit_mean:.2f} stars and bad-fit reviews average "
                f"{bad_mean:.2f}. The gap is {gap:.2f}."
            )
        return "The rating gap is not in this build."
    if "follow" in lowered:
        return f"The follow rate knob is {rate(knobs['follow_rate'])}."
    if "order" in lowered or "volume" in lowered:
        return f"The order volume knob is {count(knobs['orders'])}."
    if "price" in lowered:
        return f"The average item price knob is {money(knobs['average_item_price'])}."
    if "lost" in lowered:
        return f"The lost-sale share knob is {rate(knobs['lost_sale_share'])}."
    return "These boxes are the knobs for the dollar math. Read the note above them and the number in Cost per return."


def _mentions_group_b(lowered: str) -> bool:
    """Match group B, not the B inside the phrase A/B."""
    if "logistic" in lowered or re.search(r"\bgroup b\b", lowered):
        return True
    scrubbed = lowered.replace("a/b", " ")
    return re.search(r"\bb\b", scrubbed) is not None


def _replay_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    label = facts["label"]
    arms = facts["arms"]
    mentions_b = _mentions_group_b(lowered)
    compares = bool(re.search(r"\b(lower|lowest|compare|versus|vs|which|better)\b", lowered))
    if "wilson" in lowered and mentions_b:
        arm = arms["B"]
        return (
            f"Group B {label} is {rate(arm['proxy_return_rate'])}. "
            f"The Wilson 95% interval runs from {rate(arm['wilson_low'])} to {rate(arm['wilson_high'])}."
        )
    if re.search(r"\bgroup a\b", lowered) and not mentions_b and not compares:
        return f"Group A sends no warning. Its {label} is {rate(arms['A']['proxy_return_rate'])}."
    if re.search(r"\bgroup c\b", lowered) and not mentions_b and not compares:
        return (
            f"Group C warns from LightGBM. Its {label} is {rate(arms['C']['proxy_return_rate'])}."
        )
    if "wilson" in lowered and not mentions_b:
        return (
            "A Wilson 95% interval is a range that would contain the rate about 95 times out of 100 "
            "if the replay were repeated. The whiskers draw that range."
        )
    if "a/b" in lowered and not mentions_b and not compares:
        return (
            "An A/B test splits live shoppers into groups. "
            "This chart replays old reviews instead, so it is not that live test."
        )
    if mentions_b or compares or re.search(r"\b(rate|group|warning|bar|replay)\b", lowered):
        return (
            f"{section.insight} Group C {label} is {rate(arms['C']['proxy_return_rate'])}. {facts['banner']}."
        )
    return (
        f"This chart shows the {label} for groups A, B, and C. "
        f"The whiskers are Wilson 95% intervals. {facts['banner']}."
    )


def _rollout_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    if re.search(r"\b(roll|warn|sav|should|group|rate|dollar|cost|b|c)\b", lowered):
        return section.insight
    return "This section states the rollout decision, the net savings, and the two rates on the card above."


_REPLIES = {
    "quality": _quality_reply,
    "explorer": _explorer_reply,
    "models": _models_reply,
    "confusion": _confusion_reply,
    "importance": _importance_reply,
    "assumptions": _assumptions_reply,
    "replay": _replay_reply,
    "rollout": _rollout_reply,
}


def section_reply(question: str, section_id: str, facts: dict) -> str:
    """Answer from this section's numbers only, with formatted figures."""
    if not (question or "").strip():
        return _blank()
    section = _section(section_id, facts)
    return _REPLIES[section_id](question.strip(), facts, section)
