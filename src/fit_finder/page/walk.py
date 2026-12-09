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
    text = f"{float(value) * 100:.1f}"
    if text.endswith(".0"):
        text = text[:-2]
    return f"{text}%"


def metric(value: float) -> str:
    """Two decimals for the numbers a student reads."""
    return f"{float(value):.2f}"


def precise(value: float) -> str:
    """Four decimals for a hover, when the bar label is rounded."""
    return f"{float(value):.4f}"


PLAIN_MODELS = {
    "majority": 'Always guess "fit"',
    "logistic": "Logistic regression",
    "lightgbm": "Boosted trees (LightGBM)",
}

PLAIN_FEATURES = {
    "height_in": "Shopper height (inches)",
    "weight_lbs": "Shopper weight (pounds)",
    "age": "Shopper age",
    "bust_band": "Bust band (inches)",
    "cup": "Cup size",
    "size_index": "Size the shopper chose",
    "body_type": "Body type",
    "rented_for": "Occasion",
    "category": "Item category",
    "item_p_large": "Share of past reviews saying this item runs large",
    "item_p_small": "Share of past reviews saying this item runs small",
    "user_p_large": "Share of this shopper's past reviews saying the item ran large",
    "user_p_small": "Share of this shopper's past reviews saying the item ran small",
    "size_vs_item_median": "How this size compares with the item's usual size",
    "source": "Which retailer",
    "item_n": "How many reviews this item has",
}

ERROR_BARS = "error bars (range where the true rate likely falls)"


def plain_model(name: str) -> str:
    return PLAIN_MODELS.get(name, name)


def plain_feature(name: str) -> str:
    return PLAIN_FEATURES.get(name, name)


def rating_line(facts: dict) -> str:
    gap = facts.get("rating_gap")
    fit_mean = facts.get("fit_mean_rating")
    bad_mean = facts.get("bad_fit_mean_rating")
    if not all(isinstance(value, float) for value in (gap, fit_mean, bad_mean)):
        return ""
    return f"{fit_mean:.1f} vs {bad_mean:.1f}, a gap of {gap:.1f} points"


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
    one_of: tuple[str, ...] = ()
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
    top_name = plain_feature(str(top["feature"]))
    top_increase = float(top["log_loss_increase"])
    cost = float(facts["assumptions"]["cost_per_return"])
    stars = rating_line(facts) or "unavailable"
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
                f"{plain_model('logistic')} is the chosen model because its test log loss is the lowest, "
                f"{metric(losses['logistic'])}, versus {metric(losses['majority'])} for {plain_model('majority')}."
            ),
            all_of=("logistic", "log loss"),
            any_of=("lowest", "chosen", metric(losses["logistic"]), precise(losses["logistic"])),
        ),
        Section(
            id="confusion",
            title="Confusion matrix",
            intro=(
                "This is a grid. Each row is what the shopper actually said, and each column is what the model guessed. "
                "A square on the diagonal means the guess was right. "
                "Recall is the share of shoppers who said a word that the model also guessed."
            ),
            how=(
                f"There are two grids: {plain_model('majority')} and {plain_model('logistic')}. "
                "The number in a square is how many reviews landed there. "
                "The color is that count divided by the row, so a darker square is a larger share of that row. "
                "Compare where the dark squares sit."
            ),
            insight=(
                f"{plain_model('majority')} has a recall for small of {metric(small_recall)} "
                f"and for large of {metric(large_recall)}. It never catches those two labels."
            ),
            all_of=("recall", "small"),
            any_of=("0.00", "0", "zero", "never", "none"),
            one_of=("majority", "always guess"),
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
                f"{top_name} is first. Shuffling it raises log loss by {metric(top_increase)}."
            ),
            all_of=(),
            any_of=("top", "first", "highest", metric(top_increase), f"{top_increase:.3f}", precise(top_increase)),
            one_of=(str(top["feature"]), top_name),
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
                f"The only measured satisfaction number is the Rent the Runway rating: {stars}."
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
                f"The whiskers are {ERROR_BARS}. "
                "A warning fires when the model's chance of small plus its chance of large is at least 0.50."
            ),
            how=(
                f"Each bar is one group's {label}. The whiskers are {ERROR_BARS}. "
                f"A sends no warning, B warns from {plain_model('logistic')}, "
                f"and C warns from {plain_model('lightgbm')}. "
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
    if not section.all_of and not section.one_of:
        return False
    if section.one_of and not any(_contains(text, token) for token in section.one_of):
        return False
    if section.all_of and not all(_contains(text, token) for token in section.all_of):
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
    if re.search(r"\bweight\b", lowered) or "weight_lbs" in lowered or "shopper weight" in lowered:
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
        label = plain_feature(key)
        if re.search(rf"\b{word}\b", lowered) or key in lowered or label.lower() in lowered:
            parts = []
            for block in facts["quality"]["by_source"].values():
                parts.append(f"{block['retailer']} is at {rate(block['missing_share'][key])} for {label}")
            return f"Missing share for {label}: " + "; ".join(parts) + "."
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
            f"{plain_model(name)} {metric(facts['test'][name]['accuracy'])}"
            for name in ("majority", "logistic", "lightgbm")
        ]
        return "Test accuracy is " + ", ".join(parts) + ". Accuracy is the share of reviews where the top word was right."
    if "lightgbm" in lowered or "boosted trees" in lowered:
        return f"{plain_model('lightgbm')} test log loss is {metric(facts['test']['lightgbm']['log_loss'])}."
    if re.search(r"\bmajority\b", lowered) or "always guess" in lowered:
        return f"{plain_model('majority')} test log loss is {metric(facts['test']['majority']['log_loss'])}."
    if "calibrat" in lowered:
        return "Calibration means a stated chance of 70% should be right about 70% of the time."
    return (
        f"This chart compares test log loss for {plain_model('majority')}, {plain_model('logistic')}, "
        f"and {plain_model('lightgbm')}. A lower bar means the probabilities sit closer to the true word."
    )


def _mentions_always_guess(lowered: str) -> bool:
    return bool(re.search(r"\bmajority\b", lowered) or "always guess" in lowered)


def _confusion_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    if _mentions_always_guess(lowered) and re.search(r"\b(recall|small|large|catch|zero|never)\b", lowered):
        return section.insight
    if "logistic" in lowered and "recall" in lowered:
        per_class = facts["confusion"]["models"]["logistic"]["per_class"]
        return (
            f"{plain_model('logistic')} recall is "
            + ", ".join(f"{name} {metric(float(per_class[name]['recall']))}" for name in ("small", "fit", "large"))
            + "."
        )
    grid = (
        "Each row is what the shopper actually said, and each column is what the model guessed. "
        "A square on the diagonal means the guess was right. "
        f"The two grids are {plain_model('majority')} and {plain_model('logistic')}."
    )
    if "confusion" in lowered or "matrix" in lowered or "grid" in lowered or "diagonal" in lowered:
        return grid
    if re.search(r"\brecall\b", lowered):
        return (
            "Recall is the share of shoppers who said a word that the model also guessed. "
            f"The two grids are {plain_model('majority')} and {plain_model('logistic')}."
        )
    return grid


def _importance_reply(question: str, facts: dict, section: Section) -> str:
    lowered = question.lower()
    top = facts["importance"][0]
    top_plain = plain_feature(str(top["feature"])).lower()
    asks_winner = bool(
        re.search(r"\b(top|first|highest|most|important|biggest|largest)\b", lowered)
        or top["feature"].lower() in lowered
        or top_plain in lowered
        or ("which" in lowered and "feature" in lowered)
    )
    if asks_winner:
        return section.insight
    for row in facts["importance"]:
        code = str(row["feature"])
        label = plain_feature(code)
        if code.lower() in lowered or label.lower() in lowered:
            return f"Shuffling {label} raises log loss by {metric(float(row['log_loss_increase']))}."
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
            return f"Rent the Runway ratings: {rating_line(facts)}."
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
    asks_bars = "wilson" in lowered or "error bar" in lowered
    if asks_bars and mentions_b:
        arm = arms["B"]
        return (
            f"Group B {label} is {rate(arm['proxy_return_rate'])}. "
            f"The {ERROR_BARS} run from {rate(arm['wilson_low'])} to {rate(arm['wilson_high'])}."
        )
    if re.search(r"\bgroup a\b", lowered) and not mentions_b and not compares:
        return f"Group A sends no warning. Its {label} is {rate(arms['A']['proxy_return_rate'])}."
    if re.search(r"\bgroup c\b", lowered) and not mentions_b and not compares:
        return (
            f"Group C warns from {plain_model('lightgbm')}. Its {label} is {rate(arms['C']['proxy_return_rate'])}."
        )
    if asks_bars and not mentions_b:
        return f"The whiskers are {ERROR_BARS}."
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
        f"The whiskers are {ERROR_BARS}. {facts['banner']}."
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
