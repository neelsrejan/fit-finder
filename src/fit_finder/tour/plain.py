"""Visitor-facing sentences. Numbers stay numbers. Labels have no underscores."""

from __future__ import annotations

from typing import Any

NOT_SAVED = "Saving isn't turned on in this demo, so your note stays on this page."
NOT_CLOSED = "Saving isn't turned on in this demo, so there is nothing to close."

_REQUEST_LABELS = {
    "category": "Category",
    "size_index": "Size considered",
    "height_in": "Height (in)",
    "weight_lbs": "Weight (lb)",
    "age": "Age",
}


def review_banner(*, rows: int, notes_connected: bool, synthetic: bool, saved: bool = False) -> str:
    """Week 1 practice-set notice. Live and saved public reviews stay quiet."""
    del notes_connected, rows, saved
    if synthetic:
        return "These rows are a practice set. They are not the public reviews."
    return ""


def request_rows(request: dict) -> list[dict[str, str]]:
    rows = []
    for key, label in _REQUEST_LABELS.items():
        if key not in request or request[key] is None:
            continue
        rows.append({"Detail": label, "Amount": str(request[key])})
    return rows


def item_rows(recommendations: list[dict]) -> list[dict[str, str]]:
    rows = []
    for index, row in enumerate(recommendations, 1):
        rows.append(
            {
                "Item": f"Item {index}",
                "Reviews": str(int(row["n_reviews"])),
                "Share who said fit": f"{float(row['fit_rate']):.0%}",
                "Usual size": f"{float(row['median_fit_size']):g}",
            }
        )
    return rows


def size_story(prediction: dict | None, recommendations: list[dict], metrics: dict | None = None) -> str:
    del recommendations
    if not prediction:
        return "The size call did not return, so there is no suggestion."
    ordered = float(prediction["ordered_size"])
    word = str(prediction["fit_class"])
    confidence = float(prediction["confidence"])
    history = str(prediction.get("history") or "")
    label = (
        f"The word for the size she is holding, {ordered:g}, is {word}. "
        f"{confidence:.0%} of the model's chance sits on that word. "
        "That chance is a label for the size she is holding, not a count of reviews of this dress."
    )
    if history == "category_fallback":
        basis = "This dress is not in the public catalog, so the call does not use reviews of this exact dress."
    elif history == "item":
        basis = "This item has public reviews, so the call uses that item's history, not the similar-item list."
    elif history == "synthetic_fixture":
        basis = "This score uses the practice fixture, not the public catalog."
    else:
        basis = "The call has no item history."
    advice = size_advice_text(displayed_size(prediction, metrics))
    return f"{label} {basis} {advice}"


def trust_sentence(prediction: dict | None = None, metrics: dict | None = None) -> str:
    """The size sentence for this shopper. A switch appears only when the held-out test supports it."""
    return size_advice_text(displayed_size(prediction, metrics))


def size_change(prediction: dict | None) -> str:
    if not prediction:
        return "There is no size suggestion."
    ordered = float(prediction["ordered_size"])
    suggested = float(prediction["recommended_size"])
    if suggested == ordered:
        return f"Keep size {ordered:g}."
    return f"Change size {ordered:g} to {suggested:g}."


def dollar_line(amount: float) -> str:
    return f"The made-up shoppers illustrate ${float(amount):,.0f}. That is not money from a store."


def model_note(average_miss: float) -> str:
    del average_miss
    return "The chances were checked against the word reviewers actually used."


def training_line(rows: int | None) -> str:
    if rows is None:
        return "Checked on public reviews the model did not learn from."
    return f"Checked on {int(rows):,} public reviews."


SHOW_CALL = "The size call for this shopper is below."
UNSAVED_VISIT = "Saving isn't turned on in this demo."
APPROACH_CAPTION = (
    "Most common word always picks the word reviewers use most. "
    "Simple score is one weighted score. "
    "Many small rules combines many small checks."
)

_APPROACH_SPEC = (
    ("majority", "Most common word", "a majority-class rule"),
    ("logistic", "Simple score", "logistic regression"),
    ("lightgbm", "Many small rules", "LightGBM, a set of small trees"),
)

_APPROACH_WHY = {
    "Most common word": (
        "It always picks the word reviewers use most, which is fit. "
        "Called correctly stays close because most reviews already say fit. "
        "The average miss is worse because the chances never change."
    ),
    "Simple score": (
        "It is one weighted score for each word, using the size, the height, and the category. "
        "The average miss is the lowest of the three, so this is the score the page uses."
    ),
    "Many small rules": (
        "Many small trees vote on the word. "
        "On this split the average miss is higher than the simple score, so the extra rules were not picked."
    ),
}


def percent_points(rate: float, places: int = 1) -> float:
    """Round a share to percentage points. 0.32875 with one place is 32.9."""
    factor = 10 ** places
    return round(float(rate) * 100 * factor) / factor


def displayed_approaches(metrics: dict | None) -> list[dict]:
    """The three scores as the page prints them. Miss is two decimals. Called correctly is a whole percent."""
    metrics = metrics or {}
    chosen = metrics.get("chosen_model")
    test = metrics.get("test") or {}
    rows = []
    for key, name, algorithm in _APPROACH_SPEC:
        block = test.get(key) or {}
        rows.append(
            {
                "name": name,
                "algorithm": algorithm,
                "why": _APPROACH_WHY[name],
                "average_miss": round(float(block.get("log_loss") or 0), 2),
                "called_correctly": int(round(float(block.get("accuracy") or 0) * 100)),
                "picked": key == chosen,
            }
        )
    return rows


def displayed_size(prediction: dict | None, metrics: dict | None) -> dict:
    """Whether the page may tell her to change size.

    The nearby-size search is shown as the recommendation only when its
    held-out directional accuracy beats the usual fit size. The chance
    chart is the word mix for the size she is holding, not that comparison.
    """
    if not prediction:
        return {"known": False}
    ordered = float(prediction["ordered_size"])
    neighbor = float(prediction.get("recommended_size") if prediction.get("recommended_size") is not None else ordered)
    probs = prediction.get("probabilities") or {}
    fit_percent = int(round(float(probs["fit"]) * 100)) if "fit" in probs else None
    metrics = metrics or {}
    has_compare = "directional_accuracy" in metrics and "most_common_size_directional_accuracy" in metrics
    search = float(metrics.get("directional_accuracy") or 0)
    usual = float(metrics.get("most_common_size_directional_accuracy") or 0)
    supported = bool(has_compare and search > usual)
    return {
        "known": True,
        "ordered_size": ordered,
        "neighbor_size": neighbor,
        "fit_percent": fit_percent,
        "search_right_percent": percent_points(search) if has_compare else None,
        "usual_right_percent": percent_points(usual) if has_compare else None,
        "change_supported": supported,
        "show_change": bool(supported and neighbor != ordered),
    }


def size_advice_text(decision: dict) -> str:
    if not decision.get("known"):
        return "There is no size suggestion."
    ordered = float(decision["ordered_size"])
    fit = decision.get("fit_percent")
    lead = ""
    if isinstance(fit, int) and not isinstance(fit, bool):
        lead = (
            f"For size {ordered:g}, the model puts {fit}% of its chance on the word fit. "
            "That chart is the chance for this size. It does not compare sizes. "
        )
    if decision.get("show_change"):
        neighbor = float(decision["neighbor_size"])
        return (
            f"{lead}Change size {ordered:g} to {neighbor:g}. "
            f"On held-out reviews the nearby-size search was right {decision['search_right_percent']}% of the time, "
            f"ahead of the usual fit size at {decision['usual_right_percent']}%."
        )
    point = ""
    neighbor = decision.get("neighbor_size")
    if (
        neighbor is not None
        and float(neighbor) != ordered
        and decision.get("search_right_percent") is not None
        and not decision.get("change_supported")
    ):
        point = f" A nearby-size search would point at {float(neighbor):g}."
    held = ""
    if decision.get("search_right_percent") is not None and not decision.get("change_supported"):
        held = (
            f" On held-out reviews a nearby-size search was right {decision['search_right_percent']}% of the time "
            f"and the usual fit size was right {decision['usual_right_percent']}% of the time, "
            "so this page does not switch her size."
        )
    return f"{lead}Keep size {ordered:g}.{point}{held}"


def displayed_simulation(experiment: dict | None, hm: dict | None) -> dict:
    """Figures as the page prints them. Dollars are whole. Rates are one decimal."""
    experiment = experiment or {}
    hm = hm or {}
    content = hm.get("content") or {}
    history = hm.get("collaborative_filtering") or {}
    return {
        "shoppers": int(experiment.get("n_shoppers") or 0),
        "no_suggestion_percent": percent_points(experiment.get("return_rate_no_recs") or 0),
        "suggestion_percent": percent_points(experiment.get("return_rate_recs") or 0),
        "dollars": int(round(float(experiment.get("illustrative_dollars") or 0))),
        "cost_per_return": int(round(float(experiment.get("assumed_cost_per_return") or 20))),
        "similar_list_percent": percent_points(content.get("hit_rate") or 0),
        "history_list_percent": percent_points(history.get("hit_rate") or 0),
    }


def simulation_captions(experiment: dict, hm: dict) -> list[str]:
    shown = displayed_simulation(experiment, hm)
    return [
        (
            f"Simulated. {shown['shoppers']:,} made-up shoppers. "
            f"No-suggestion group {shown['no_suggestion_percent']}%. "
            f"Suggestion group {shown['suggestion_percent']}%. "
            "This is not the fit model's test score. "
            "It supports whether the suggestion arm returned less often in the simulation."
        ),
        (
            f"Illustrative. ${shown['dollars']:,} at ${shown['cost_per_return']} per return. "
            "Not store revenue. It pictures the gap between those two simulated rates."
        ),
        (
            f"Made-up file, not H&M customers. "
            f"Similar-item list {shown['similar_list_percent']}%. "
            f"Purchase-history list {shown['history_list_percent']}%. "
            "It supports which list found a kept item more often on that file."
        ),
    ]


def nudge_sentence() -> str:
    return trust_sentence(None)


def simulated_rows(walk: dict[str, Any]) -> list[dict[str, str]]:
    experiment = walk["experiment"]
    hm = walk["hm"]
    return [
        {
            "What": "Return rate without recommendations",
            "Number": f"{experiment['return_rate_no_recs']:.1%}",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Return rate with recommendations",
            "Number": f"{experiment['return_rate_recs']:.1%}",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Illustrative dollars",
            "Number": f"${float(experiment['illustrative_dollars']):,.0f}",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Similar-item list on a made-up purchase file",
            "Number": f"{percent_points(hm['content']['hit_rate']):.1f}%",
            "Kind": "Made-up file, not H&M customers",
        },
        {
            "What": "Purchase-history list on that same file",
            "Number": f"{percent_points(hm['collaborative_filtering']['hit_rate']):.1f}%",
            "Kind": "Made-up file, not H&M customers",
        },
    ]


POWER_BI_PARAGRAPH = (
    "There is no shared chart to open. "
    "A free account cannot publish one, so the numbers stay on this page."
)
