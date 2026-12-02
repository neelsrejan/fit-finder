"""Talk-back for one week of the tour.

Python builds the chart context and checks every number. Groq writes the
reply when GROQ_API_KEY is set and LLM_BACKEND is not turned off. The key
is read from the environment and is never written into a reply. With no
key, the answer is read from the chart counts. A figure that is not in
the context is left out.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

# Groq's chat route. This is not the OpenAI service.
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
NO_KEY_NOTE = "The hosted model is not connected. This answer is read from the chart on the page."
REJECTED_NOTE = "The hosted reply used a figure that is not in this week's chart, so that figure was left out."
UNAVAILABLE_NOTE = "The hosted model did not return an answer. This answer is read from the chart on the page."
LONG_QUESTION_NOTE = "That question is too long to send. Try a shorter one."
BEHIND_SHOW_ME = "The size call stays behind Show me."
MAX_QUESTION_CHARS = 500
_OFF_BACKENDS = frozenset({"deterministic", "off", "none"})
_NUMBER = re.compile(r"(?<![A-Za-z])(\d+(?:\.\d+)?)")
_SIZE = re.compile(r"\bsize\s+(\d+(?:\.\d+)?)", re.I)
_SENTENCE = re.compile(r"[^.!?]+[.!?]+|[^.!?]+$")
_HIDDEN_ASK = ("size call", "what size should", "which size should", "change her size", "recommend a size")
_INVENTED_CHANCE = re.compile(
    r"%|\bpercent\b|\bchance\b|\bprobability\b|\bodds\b|\btwo[- ]thirds\b",
    re.I,
)
_FIT_ORDER = ("fit", "small", "large")
_CHART_TITLE = "Reviews by the word the shopper used"


@dataclass(frozen=True)
class AgentReply:
    text: str
    fallback: bool
    note: str


def hosted_model_on() -> bool:
    """The model path is on when a Groq key is present and the backend is not forced off."""
    backend = os.environ.get("LLM_BACKEND", "").strip().lower()
    if backend in _OFF_BACKENDS:
        return False
    return bool(os.environ.get("GROQ_API_KEY", "").strip())


def week_facts(week: int, walk: dict[str, Any] | None, *, revealed: bool = False) -> dict[str, Any]:
    """Numbers and chart series the agent may use. Built from the walk, not from a model.

    Week 1 gets the shopper card and the review chart that are already on the page.
    The size call, the miss, and the illustration dollars stay out of week 1.
    ``revealed`` does not add those fields. Show me only unlocks the finding block.
    """
    del revealed
    walk = walk or {}
    profile = walk.get("profile") or {}
    prediction = walk.get("prediction") or {}
    metrics = walk.get("metrics") or {}
    chosen = str(metrics.get("chosen_model") or "")
    test = (metrics.get("test") or {}).get(chosen) or {}
    experiment = walk.get("experiment") or {}
    facts: dict[str, Any] = {"week": int(week), "reviews": profile.get("rows")}
    if int(week) == 1:
        facts.update(_week_one_context(profile, walk.get("case") or {}))
        return facts
    if int(week) >= 2:
        facts["ordered_size"] = prediction.get("ordered_size")
        facts["suggested_size"] = prediction.get("recommended_size")
        facts["confidence"] = prediction.get("confidence")
    if int(week) >= 3:
        facts["average_miss"] = test.get("log_loss")
    if int(week) >= 4:
        facts["illustration_dollars"] = experiment.get("illustrative_dollars")
    return facts


def advise(
    facts: dict[str, Any],
    question: str = "",
    *,
    transport: Any = None,
    timeout: float = 15.0,
    revealed: bool = False,
) -> AgentReply:
    """Answer the visitor's question from the chart context.

    No key, or LLM_BACKEND turned off, reads the chart. A key calls Groq.
    A draft that invents a figure loses that sentence. The canned paragraph
    is not the reply.
    """
    asked = " ".join(str(question or "").split())
    grounded = _grounded(facts, asked, revealed=revealed)
    if len(asked) > MAX_QUESTION_CHARS:
        return AgentReply(grounded, True, LONG_QUESTION_NOTE)
    if not hosted_model_on():
        return AgentReply(grounded, True, NO_KEY_NOTE)
    key = os.environ.get("GROQ_API_KEY", "").strip()
    model = os.environ.get("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
    try:
        draft = _complete(key, model, _prompt(facts, asked, revealed=revealed), transport=transport, timeout=timeout)
    except Exception:
        return AgentReply(grounded, True, UNAVAILABLE_NOTE)
    if not str(draft or "").strip():
        return AgentReply(grounded, True, UNAVAILABLE_NOTE)
    if key in draft or "GROQ_API_KEY" in draft:
        return AgentReply(grounded, True, REJECTED_NOTE)
    repaired = _repair(draft, facts)
    if repaired is None:
        return AgentReply(grounded, True, REJECTED_NOTE)
    if repaired != draft.strip():
        return AgentReply(repaired, True, REJECTED_NOTE)
    return AgentReply(repaired, False, "")


def numbers_match(text: str, facts: dict[str, Any]) -> bool:
    """Every number in the reply has to be one of the supplied figures."""
    allowed = _allowed_numbers(facts)
    cleaned = _strip_thousands(text)
    for raw in _NUMBER.findall(cleaned):
        value = float(raw)
        if not any(abs(value - known) <= 0.05 for known in allowed):
            return False
    sizes = _allowed_sizes(facts)
    for raw in _SIZE.findall(cleaned):
        value = float(raw)
        if not any(abs(value - known) <= 0.05 for known in sizes):
            return False
    return True


def _week_one_context(profile: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    fit = profile.get("fit") or {}
    counts = [int(fit.get(name) or 0) for name in _FIT_ORDER]
    context: dict[str, Any] = {
        "shoppers": profile.get("users"),
        "items": profile.get("items"),
        "charts": [
            {
                "title": _CHART_TITLE,
                "description": (
                    "One bar for each word a shopper used: fit, small, and large. "
                    "The height is the number of reviews, not a chance of a good fit."
                ),
                "x_axis": "Word the shopper used",
                "y_axis": "Number of reviews",
                "categories": list(_FIT_ORDER),
                "counts": counts,
            }
        ],
    }
    sources = profile.get("by_source") or {}
    if sources:
        context["sources"] = {str(name): int(count) for name, count in sources.items()}
    if case:
        context["shopper"] = {
            "title": case.get("title"),
            "category": case.get("category"),
            "size_on_page": case.get("size_index"),
            "height_in": case.get("height_in"),
            "price": case.get("price"),
        }
    return context


def _grounded(facts: dict[str, Any], question: str, *, revealed: bool) -> str:
    """A reply that quotes the chart and does not invent a probability."""
    hidden = (not revealed) and any(phrase in question.lower() for phrase in _HIDDEN_ASK)
    body = _chart_sentence(facts) or _later_week_line(facts)
    if hidden:
        return f"{BEHIND_SHOW_ME} {body}".strip()
    return body


def _chart_sentence(facts: dict[str, Any]) -> str:
    charts = facts.get("charts") or []
    if not charts:
        return ""
    chart = charts[0]
    names = list(chart.get("categories") or [])
    counts = list(chart.get("counts") or [])
    pairs = ", ".join(f"{name} {int(count):,}" for name, count in zip(names, counts))
    title = str(chart.get("title") or "chart")
    sentence = f"The chart {title} shows {pairs}."
    reviews = facts.get("reviews")
    if isinstance(reviews, (int, float)) and not isinstance(reviews, bool):
        sentence += f" The review total is {int(reviews):,}."
    return sentence


def _later_week_line(facts: dict[str, Any]) -> str:
    week = int(facts.get("week") or 1)
    if week >= 2:
        return _size_line(facts)
    reviews = facts.get("reviews")
    if isinstance(reviews, (int, float)) and not isinstance(reviews, bool):
        return f"This week has {int(reviews):,} public reviews."
    return "This week shows the public reviews."


def _repair(text: str, facts: dict[str, Any]) -> str | None:
    kept: list[str] = []
    for sentence in _SENTENCE.findall(str(text or "")):
        piece = " ".join(sentence.split())
        if not piece:
            continue
        if not numbers_match(piece, facts):
            continue
        if _invented_chance(piece, facts):
            continue
        if facts.get("suggested_size") is None and _leaks_size_call(piece):
            continue
        kept.append(piece)
    if not kept:
        return None
    return " ".join(kept)


def _invented_chance(sentence: str, facts: dict[str, Any]) -> bool:
    """Week 1 bars are counts. A percent or a chance is not one of those counts."""
    if int(facts.get("week") or 1) != 1:
        return False
    return bool(_INVENTED_CHANCE.search(sentence))


def _leaks_size_call(sentence: str) -> bool:
    lowered = sentence.lower()
    return "change size" in lowered or "recommended size" in lowered or "size call" in lowered


def _size_line(facts: dict[str, Any]) -> str:
    ordered = facts.get("ordered_size")
    suggested = facts.get("suggested_size")
    if ordered is None or suggested is None:
        return "The size call is not on this page yet."
    if float(suggested) == float(ordered):
        return f"Keep size {float(ordered):g}."
    return f"Change size {float(ordered):g} to {float(suggested):g}."


def _allowed_numbers(facts: dict[str, Any]) -> set[float]:
    found: set[float] = set()

    def walk(value: Any, key: str | None) -> None:
        if key == "week" or isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            number = float(value)
            found.add(number)
            found.add(round(number, 2))
            if 0 < abs(number) <= 1:
                found.add(round(number * 100))
            if number >= 1000:
                found.add(float(f"{number:.0f}"))
            return
        if isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, str(child_key))
        elif isinstance(value, (list, tuple)):
            for child in value:
                walk(child, None)

    walk(facts, None)
    return found


def _allowed_sizes(facts: dict[str, Any]) -> set[float]:
    found: set[float] = set()
    shopper = facts.get("shopper") or {}
    page = shopper.get("size_on_page") if isinstance(shopper, dict) else None
    if isinstance(page, (int, float)) and not isinstance(page, bool):
        found.add(float(page))
    for key in ("ordered_size", "suggested_size"):
        value = facts.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            found.add(float(value))
    return found


def _prompt(facts: dict[str, Any], question: str, *, revealed: bool) -> tuple[str, str]:
    system = (
        "Answer the visitor's question in two or three plain sentences. "
        "Use only numbers that appear in the context. "
        "The bars are counts of reviews. Do not invent a probability, a percentage, or a chance of a good fit. "
        "Do not state a size recommendation. "
        "Do not mention a vendor, a key, or a file path."
    )
    if not revealed:
        system += " The size call is not available yet. Do not guess it."
    payload = {"context": facts, "question": question or "What does the chart show?"}
    return system, json.dumps(payload)


def _strip_thousands(text: str) -> str:
    cleaned = str(text or "")
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", cleaned)
    return cleaned


def _complete(
    key: str,
    model: str,
    prompt: tuple[str, str],
    *,
    transport: Any,
    timeout: float,
) -> str:
    import httpx

    system, user = prompt
    own = transport is None
    client = httpx.Client(transport=transport, timeout=timeout) if transport is not None else httpx.Client(timeout=timeout)
    try:
        response = client.post(
            GROQ_CHAT_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.2,
                "max_tokens": 400,
            },
        )
        response.raise_for_status()
        body = response.json()
        return str(body["choices"][0]["message"].get("content") or "")
    finally:
        if own:
            client.close()
