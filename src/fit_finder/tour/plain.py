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
    """Week 1 only. Saving is reported under the Save button, after it is pressed."""
    del notes_connected
    if synthetic:
        return "These rows are a practice set. They are not the public reviews."
    count = f"{int(rows):,} public reviews"
    if saved:
        return f"These are the saved copy of {count}."
    return f"These are {count} from the live server."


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


def size_story(prediction: dict | None, recommendations: list[dict]) -> str:
    del recommendations
    if not prediction:
        return "The size call did not return, so there is no suggestion."
    ordered = float(prediction["ordered_size"])
    suggested = float(prediction["recommended_size"])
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
    change = size_change(prediction)
    if suggested < ordered:
        why = "A smaller nearby size has a higher chance of the word fit for her height and weight."
    elif suggested > ordered:
        why = "A larger nearby size has a higher chance of the word fit for her height and weight."
    else:
        why = "That is already the size with the highest chance of the word fit."
    return f"{label} {basis} {change} {why}"


def trust_sentence(prediction: dict | None = None) -> str:
    """Week 3 only. A nudge, not a second suggestion."""
    if not prediction:
        return (
            "On past reviews the size most reviewers said fit is still hard to beat. "
            "Treat a nearby size as a nudge to check, not a promise."
        )
    ordered = float(prediction["ordered_size"])
    suggested = float(prediction["recommended_size"])
    if suggested == ordered:
        return (
            f"For this shopper the search of similar sizes stays on {ordered:g}. "
            "On past reviews the size most reviewers said fit is still hard to beat, "
            "so treat that size as a check, not a promise."
        )
    return (
        f"For this shopper the search of similar sizes points to {suggested:g}. "
        "On past reviews the size most reviewers said fit is still hard to beat, "
        f"so treat {suggested:g} as a nudge to check, not a promise."
    )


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
SAVED_NOTICE = "The free server did not answer in time, so these are the saved public reviews."
UNSAVED_VISIT = "Saving isn't turned on in this demo."
APPROACH_CAPTION = (
    "Most common word always picks the word reviewers use most. "
    "Simple score is one weighted score. "
    "Many small rules combines many small checks."
)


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
            "Number": f"{hm['content']['hit_rate']:.0%}",
            "Kind": "Made-up file, not H&M customers",
        },
        {
            "What": "Purchase-history list on that same file",
            "Number": f"{hm['collaborative_filtering']['hit_rate']:.0%}",
            "Kind": "Made-up file, not H&M customers",
        },
    ]


POWER_BI_PARAGRAPH = (
    "There is no shared chart to open. "
    "A free account cannot publish one, so the numbers stay on this page."
)
