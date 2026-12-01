"""Visitor-facing sentences. Numbers stay numbers. Labels have no underscores."""

from __future__ import annotations

from typing import Any

NOT_SAVED = "Note not saved: saving is not connected in this demo"
NOT_CLOSED = "Nothing to close: saving is not connected in this demo"

_REQUEST_LABELS = {
    "category": "Category",
    "size_index": "Size considered",
    "height_in": "Height (in)",
    "weight_lbs": "Weight (lb)",
    "age": "Age",
}


def review_banner(*, rows: int, notes_connected: bool, synthetic: bool) -> str:
    """Week 1 only. Do not call the API database Neon when saving is not connected."""
    if synthetic:
        return (
            "CI fallback. These rows are synthetic. They are not the public reviews. "
            "Saving a note is not connected in this demo."
        )
    if notes_connected:
        return f"This demo can read and save against the public review table. {int(rows):,} reviews."
    return (
        f"The size model was trained on {int(rows):,} public reviews. "
        "This page reads them through the API. Saving a note is not connected in this demo."
    )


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
    if not prediction:
        return "The size call did not return, so there is no suggestion."
    ordered = float(prediction["ordered_size"])
    suggested = float(prediction["recommended_size"])
    word = str(prediction["fit_class"])
    confidence = float(prediction["confidence"])
    reviews = sum(int(row.get("n_reviews") or 0) for row in recommendations)
    history = str(prediction.get("history") or "")
    if history == "category_fallback":
        basis = (
            "This dress is not in the public catalog, so the call uses the usual fit size "
            "for this category, not reviews of this exact dress."
        )
    elif history == "item":
        basis = f"Reviewers of this item left {reviews:,} reviews."
    elif history == "synthetic_fixture":
        basis = "This score uses the practice fixture, not the public catalog."
    else:
        basis = "The call has no item history."
    if suggested < ordered:
        move = (
            f"A smaller nearby size has a higher chance of the word fit, "
            f"so the suggestion is {suggested:g} instead of the {ordered:g} she is holding."
        )
    elif suggested > ordered:
        move = (
            f"A larger nearby size has a higher chance of the word fit, "
            f"so the suggestion is {suggested:g} instead of the {ordered:g} she is holding."
        )
    else:
        move = f"The size she is holding, {ordered:g}, already has the highest chance of the word fit."
    return (
        f"The size she is holding looks like {word}. "
        f"{confidence:.0%} of the chance sits on that word. {basis} {move}"
    )


def nudge_sentence() -> str:
    return (
        "On the held-out reviews, suggesting a nearby size was less accurate "
        "than always suggesting the size that most reviewers said fit."
    )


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
            "Number": f"{experiment['illustrative_dollars']:.0f}",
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
        {
            "What": "Shopper facts",
            "Number": "Who the simulated shoppers were",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Model scores",
            "Number": "Held-out predictions from the public reviews",
            "Kind": "Public reviews",
        },
        {
            "What": "Shopper events",
            "Number": "Simulated impressions, clicks, and returns",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Experiment groups",
            "Number": "Recommendations shown, or not shown",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Assumptions",
            "Number": "The named chances behind the dollars",
            "Kind": "Simulated shoppers",
        },
        {
            "What": "Experiment summary",
            "Number": "The same simulated readout as the chart",
            "Kind": "Simulated shoppers",
        },
    ]


POWER_BI_PARAGRAPH = (
    "Power BI isn't connected in this demo. "
    "A free license can't publish a public link. "
    "The dashboard files are in the repository."
)
