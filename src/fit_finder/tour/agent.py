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
# llama-3.1-8b-instant was shut down for Groq free and developer tiers on 2026-08-16.
DEFAULT_GROQ_MODEL = "qwen/qwen3.8-27b"
_RETIRED_MODELS = frozenset({"llama-3.1-8b-instant", "llama-3.3-70b-versatile"})
NO_KEY_NOTE = "The hosted model is not connected. This answer is read from the chart on the page."
REJECTED_NOTE = "A sentence was left out because it used a number that is not on this chart."
CUT_NOTE = "A sentence was left out because it was cut off."
UNAVAILABLE_NOTE = "The hosted model did not return an answer. This answer is read from the chart on the page."
BUSY_NOTE = "The hosted model is busy right now. This answer is read from the chart on the page."
LONG_QUESTION_NOTE = "That question is too long to send. Try a shorter one."
BEHIND_SHOW_ME = "The size call stays behind Show me."
MAX_QUESTION_CHARS = 500
_OFF_BACKENDS = frozenset({"deterministic", "off", "none"})
_NUMBER = re.compile(r"(?<![A-Za-z])(\d+(?:\.\d+)?)")
_SIZE = re.compile(r"\bsize\s+(\d+(?:\.\d+)?)", re.I)
_HIDDEN_ASK = ("size call", "what size should", "which size should", "change her size", "recommend a size")
_SMALL_COUNTS = r"one|two|three|four|five|six|seven|eight|nine|ten"
_FRACTION_WORDS = (
    r"half|halves|third|thirds|quarter|quarters|fifth|fifths|"
    r"sixth|sixths|seventh|sevenths|eighth|eighths|ninth|ninths|tenth|tenths"
)
_WORDED_SHARE = re.compile(
    rf"\btwo[- ]thirds\b|\bthree[- ]quarters\b"
    rf"|\b(?:{_SMALL_COUNTS})\s+out\s+of\b"
    rf"|\b(?:a|{_SMALL_COUNTS})\s+(?:{_FRACTION_WORDS})\b"
    rf"|\b(?:half|thirds|quarters)\b",
    re.I,
)
_PERCENT_WORD = re.compile(r"%|\bpercent\b|\bper\s+cent\b|\bpct\b", re.I)
_PERCENT_VALUE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:%|\bpercent\b|\bper\s+cent\b|\bpct\b)",
    re.I,
)
_OUTCOME = re.compile(r"\b(?:chance|probability|odds|likelihood)\b", re.I)
_WORDED_AMOUNT = re.compile(
    r"\b(?:eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
    r"|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
    r"|hundred|thousand|million|billion)\b",
    re.I,
)
_MONEY_CLAIM = re.compile(r"\b(?:save|saved|saving|savings|illustration|illustrate)\b", re.I)
_WORDED_MONEY = re.compile(r"\b(?:dollar|dollars)\b|\$", re.I)
_FIT_ORDER = ("fit", "small", "large")
_CHART_TITLE = "Reviews by the word the shopper used"
_SOURCE_NAMES = {"renttherunway": "Rent the Runway", "modcloth": "ModCloth"}


@dataclass(frozen=True)
class AgentReply:
    text: str
    fallback: bool
    note: str


class HostedCallError(Exception):
    """A Groq call failed. ``reason`` is safe to show. It has no key and no body."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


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
    Later weeks get only that week's charts, using the same rounded figures the page prints.
    """
    del revealed
    walk = walk or {}
    profile = walk.get("profile") or {}
    if int(week) <= 1:
        facts: dict[str, Any] = {"week": 1, "reviews": profile.get("rows")}
        facts.update(_week_one_context(profile, walk.get("case") or {}))
        return facts
    if int(week) == 2:
        return _week_two_context(walk)
    return _week_three_context(walk)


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
    model = _model_name()
    try:
        draft = _complete(key, model, _prompt(facts, asked, revealed=revealed), transport=transport, timeout=timeout)
    except HostedCallError as exc:
        if exc.reason == "busy":
            return AgentReply(grounded, True, BUSY_NOTE)
        return AgentReply(grounded, True, _unavailable(exc.reason))
    except Exception as exc:
        return AgentReply(grounded, True, _unavailable(type(exc).__name__))
    if not str(draft or "").strip():
        return AgentReply(grounded, True, _unavailable("empty content"))
    if key in draft or "GROQ_API_KEY" in draft:
        return AgentReply(grounded, True, REJECTED_NOTE)
    repaired, reason, dropped = _repair(draft, facts)
    if repaired is None:
        return AgentReply(grounded, True, _drop_note(reason))
    shown = _with_week_two_finding(_present(repaired, facts), facts, asked)
    if dropped:
        return AgentReply(shown, True, _drop_note(reason))
    return AgentReply(shown, False, "")


def numbers_match(text: str, facts: dict[str, Any]) -> bool:
    """Every number in the reply has to be one of the supplied figures.

    A leading list number is not a figure. A size that is already in the
    facts is not an invented figure.
    """
    allowed = _allowed_numbers(facts)
    cleaned = _strip_list_marks(_strip_thousands(text))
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


def _rounded_percent(count: int, total: int) -> int:
    if total <= 0:
        return 0
    return int((100 * count + total // 2) // total)


def _rounded_ratio(numer: int, denom: int) -> float:
    if denom <= 0:
        return 0.0
    return ((numer * 10 + denom // 2) // denom) / 10


def _hundredths(numer: int, denom: int) -> float:
    if denom <= 0:
        return 0.0
    return ((numer * 100 + denom // 2) // denom) / 100


def _week_one_context(profile: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    fit = profile.get("fit") or {}
    counts = [int(fit.get(name) or 0) for name in _FIT_ORDER]
    total = int(profile.get("rows") or sum(counts) or 0)
    shares = [
        {"word": name, "count": count, "percent": _rounded_percent(count, total)}
        for name, count in zip(_FIT_ORDER, counts)
    ]
    by_name = {row["word"]: row["count"] for row in shares}
    context: dict[str, Any] = {
        "shoppers": profile.get("users"),
        "items": profile.get("items"),
        "charts": [
            {
                "title": _CHART_TITLE,
                "description": (
                    "Bar height is how many reviews used that word. "
                    "percent is the rounded share of reviews. Not a size prediction."
                ),
                "x_axis": "Word the shopper used",
                "y_axis": "Number of reviews",
                "categories": list(_FIT_ORDER),
                "counts": counts,
                "shares": shares,
                "ratios": {
                    "fit_per_small": _rounded_ratio(by_name["fit"], by_name["small"]),
                    "fit_per_large": _rounded_ratio(by_name["fit"], by_name["large"]),
                    "small_per_large": _rounded_ratio(by_name["small"], by_name["large"]),
                },
            }
        ],
    }
    shoppers = profile.get("users")
    reviews = profile.get("rows")
    if isinstance(reviews, int) and isinstance(shoppers, int) and shoppers > 0:
        context["derived"] = {
            "reviews_per_shopper": _hundredths(int(reviews), int(shoppers)),
            "reviews_minus_shoppers": int(reviews) - int(shoppers),
        }
    sources = profile.get("by_source") or {}
    if sources:
        context["sources"] = {
            _SOURCE_NAMES.get(str(name), str(name)): int(count) for name, count in sources.items()
        }
    if case:
        context["shopper"] = {
            "title": case.get("title"),
            "category": case.get("category"),
            "size_on_page": case.get("size_index"),
            "height_in": case.get("height_in"),
            "price": case.get("price"),
        }
    return context


def _percent_points(value: float) -> int:
    return int(float(value) * 100 + 0.5)


def _bar_chart(title: str, names: list[str], percents: list[int]) -> dict[str, Any]:
    return {
        "title": title,
        "categories": names,
        "counts": percents,
        "shares": [{"word": name, "percent": percent} for name, percent in zip(names, percents)],
    }


def _week_two_context(walk: dict[str, Any]) -> dict[str, Any]:
    from fit_finder.tour.plain import displayed_approaches, displayed_size

    prediction = walk.get("prediction") or {}
    metrics = walk.get("metrics") or {}
    decision = displayed_size(prediction or None, metrics)
    approaches = displayed_approaches(metrics)
    rows = list(walk.get("recommendations") or [])[:5]
    facts: dict[str, Any] = {
        "week": 2,
        "approaches": approaches,
        "charts": [
            {
                "title": "How many reviews each similar item has",
                "categories": [f"Item {index}" for index in range(1, len(rows) + 1)],
                "counts": [int(row.get("n_reviews") or 0) for row in rows],
            },
            {
                "title": "Average miss, lower is better",
                "categories": [row["name"] for row in approaches],
                "counts": [row["average_miss"] for row in approaches],
            },
        ],
    }
    if decision.get("known"):
        for key, value in decision.items():
            if value is not None:
                facts[key] = value
        if decision.get("show_change"):
            facts["suggested_size"] = decision.get("neighbor_size")
    return facts


def _week_three_context(walk: dict[str, Any]) -> dict[str, Any]:
    from fit_finder.tour.plain import displayed_simulation, displayed_size

    experiment = walk.get("experiment") or {}
    hm = walk.get("hm") or {}
    shown = displayed_simulation(experiment, hm)
    decision = displayed_size(walk.get("prediction") or None, walk.get("metrics") or {})
    facts: dict[str, Any] = {
        "week": 3,
        "shoppers": shown["shoppers"],
        "no_suggestion_percent": shown["no_suggestion_percent"],
        "suggestion_percent": shown["suggestion_percent"],
        "dollars": shown["dollars"],
        "cost_per_return": shown["cost_per_return"],
        "similar_list_percent": shown["similar_list_percent"],
        "history_list_percent": shown["history_list_percent"],
        "charts": [
            {
                "title": "Proxy return rate (bad-fit reviews: small or large) by group",
                "kind": "Simulated",
                "categories": ["No-suggestion group", "Suggestion group"],
                "counts": [shown["no_suggestion_percent"], shown["suggestion_percent"]],
            },
            {
                "title": "Made-up purchase file",
                "kind": "Made-up file",
                "categories": ["Similar-item list", "Purchase-history list"],
                "counts": [shown["similar_list_percent"], shown["history_list_percent"]],
            },
        ],
    }
    if decision.get("known"):
        for key, value in decision.items():
            if value is not None:
                facts[key] = value
        if decision.get("show_change"):
            facts["suggested_size"] = decision.get("neighbor_size")
    return facts


def _grounded(facts: dict[str, Any], question: str, *, revealed: bool) -> str:
    """A reply that quotes the chart and does not invent a probability."""
    week = int(facts.get("week") or 1)
    hidden = week <= 1 and (not revealed) and any(phrase in question.lower() for phrase in _HIDDEN_ASK)
    if week <= 1:
        body = _week_one_answer(facts, question)
    else:
        body = _later_week_answer(facts, question)
    if hidden:
        return f"{BEHIND_SHOW_ME} {body}".strip()
    return body


def _asks_size(question: str) -> bool:
    lowered = question.lower()
    return any(word in lowered for word in ("size", "switch"))


def _asks_size_or_fit(question: str) -> bool:
    return bool(re.search(r"\b(size|sizes|switch|fit|fitting)\b", question or "", re.I))


def _asks_models(question: str) -> bool:
    lowered = question.lower()
    return any(word in lowered for word in ("model", "algorithm", "miss", "logistic", "lightgbm", "majority", "approach", "score"))


def _week_one_answer(facts: dict[str, Any], question: str) -> str:
    claim = _claim_sentence(facts, question)
    if claim:
        return claim
    counted = _asked_count(facts, question)
    if counted:
        return counted
    return _chart_sentence(facts) or _later_week_line(facts)


def _asked_count(facts: dict[str, Any], question: str) -> str:
    """A count question gets that count. A chart question still gets the bars."""
    lowered = question.lower()
    if not any(phrase in lowered for phrase in ("how many", "number of", "count of")):
        return ""
    if "review" in lowered and any(word in lowered for word in ("shopper", "customer")):
        return ""
    if any(word in lowered for word in ("shopper", "customer")) and "review" not in lowered:
        shoppers = facts.get("shoppers")
        if isinstance(shoppers, int):
            return f"There are {shoppers:,} shoppers."
    if "item" in lowered and "review" not in lowered and "word" not in lowered:
        items = facts.get("items")
        if isinstance(items, int):
            return f"There are {items:,} items."
    if "review" in lowered and not any(word in lowered for word in ("fit", "small", "large", "word", "chart")):
        reviews = facts.get("reviews")
        if isinstance(reviews, int):
            return f"There are {reviews:,} reviews."
    return ""


def _approach_blurb(facts: dict[str, Any]) -> str:
    approaches = facts.get("approaches") or []
    bits = [
        (
            f"{row['name']} is {row['algorithm']}. "
            f"Average miss {float(row['average_miss']):.2f}. Called correctly {row['called_correctly']}%."
        )
        for row in approaches
    ]
    picked = next((row["name"] for row in approaches if row.get("picked")), "")
    picked_bit = f" {picked} is the one this page uses." if picked else ""
    return f"{' '.join(bits)}{picked_bit}".strip()


def _later_week_answer(facts: dict[str, Any], question: str) -> str:
    from fit_finder.tour.plain import short_size_line, size_advice_text

    if int(facts.get("week") or 1) >= 3:
        return _simulation_answer(facts, question)
    asked = question.strip()
    if asked and _asks_size(asked):
        return size_advice_text(facts) if facts.get("known") else "The size she is holding is not on this page."
    blurb = _approach_blurb(facts)
    if not asked and facts.get("known"):
        return f"{blurb} {short_size_line(facts)}".strip()
    if blurb:
        return blurb
    return short_size_line(facts) if facts.get("known") else "The size she is holding is not on this page."


def _simulation_answer(facts: dict[str, Any], question: str) -> str:
    from fit_finder.tour.plain import short_size_line

    lowered = question.lower()
    if question.strip() and _asks_size(lowered) and "model" not in lowered and "suggestion" not in lowered:
        return short_size_line(facts) if facts.get("known") else "The size she is holding is not on this page."
    claim = "suggestion" in lowered or "best" in lowered or "model" in lowered
    opening = "No. The suggestion group is a simulated arm, not the fit model's test score. " if claim else ""
    dollars = facts.get("dollars")
    money = f"${int(dollars):,}" if isinstance(dollars, (int, float)) and not isinstance(dollars, bool) else ""
    shoppers = facts.get("shoppers")
    shopper_bit = f"{int(shoppers):,} made-up shoppers" if isinstance(shoppers, int) else "made-up shoppers"
    return (
        f"{opening}"
        f"The proxy return rate (bad-fit reviews: small or large) is {facts.get('no_suggestion_percent')}% for the no-suggestion group "
        f"and {facts.get('suggestion_percent')}% for the suggestion group, on {shopper_bit}. "
        f"The illustrative dollars for that gap are {money}. That is not store revenue. "
        f"The made-up purchase file, not store customers, shows {facts.get('similar_list_percent')}% "
        f"for the similar-item list and {facts.get('history_list_percent')}% for the purchase-history list."
    )


def _claim_sentence(facts: dict[str, Any], question: str) -> str:
    """Judge a reviews-versus-shoppers claim from the page metrics."""
    lowered = question.lower()
    if "review" not in lowered or not any(word in lowered for word in ("shopper", "customer")):
        return ""
    reviews = facts.get("reviews")
    shoppers = facts.get("shoppers")
    derived = facts.get("derived") or {}
    if not isinstance(reviews, int) or not isinstance(shoppers, int):
        return ""
    relation = "more" if reviews > shoppers else "not more"
    opening = "Yes." if reviews > shoppers else "No."
    ratio = derived.get("reviews_per_shopper")
    ratio_bit = f" That is {ratio} reviews per shopper." if ratio is not None else ""
    return (
        f"{opening} There are {reviews:,} reviews and {shoppers:,} shoppers, "
        f"so there are {relation} reviews than customers.{ratio_bit}"
    )


def _chart_sentence(facts: dict[str, Any]) -> str:
    charts = facts.get("charts") or []
    if not charts:
        return ""
    chart = charts[0]
    names = list(chart.get("categories") or [])
    counts = list(chart.get("counts") or [])
    shares = {str(row.get("word")): row.get("percent") for row in chart.get("shares") or []}
    bits = []
    for name, count in zip(names, counts):
        percent = shares.get(name)
        if isinstance(percent, (int, float)) and not isinstance(percent, bool):
            bits.append(f"{name} {int(count):,} ({int(percent)}%)")
        else:
            bits.append(f"{name} {int(count):,}")
    title = str(chart.get("title") or "chart")
    sentence = f"The chart {title} shows {', '.join(bits)}."
    reviews = facts.get("reviews")
    if isinstance(reviews, (int, float)) and not isinstance(reviews, bool):
        sentence += f" The review total is {int(reviews):,}."
    sentence += " The chart does not predict this shopper, and it does not show a dollar amount."
    return sentence


def _later_week_line(facts: dict[str, Any]) -> str:
    week = int(facts.get("week") or 1)
    if week >= 2:
        return _size_line(facts)
    reviews = facts.get("reviews")
    if isinstance(reviews, (int, float)) and not isinstance(reviews, bool):
        return f"This week has {int(reviews):,} public reviews."
    return "This week shows the public reviews."


def _sentences(text: str) -> list[str]:
    """Split on sentence ends that are outside quotation marks.

    A decimal point between digits stays inside the sentence.
    """
    parts: list[str] = []
    buf: list[str] = []
    quoted = False
    raw = str(text or "")
    for index, char in enumerate(raw):
        if char in {'"', "“", "”"}:
            quoted = not quoted
            buf.append(char)
            continue
        buf.append(char)
        if not quoted and char in ".!?":
            if char == "." and (_keeps_the_period(raw, index)):
                continue
            piece = "".join(buf).strip()
            if piece:
                parts.append(piece)
            buf = []
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _dangling_quote(sentence: str) -> bool:
    return (sentence.count('"') + sentence.count("“") + sentence.count("”")) % 2 == 1


def _drop_note(reason: str) -> str:
    if reason == "cut":
        return CUT_NOTE
    if reason == "both":
        return f"{REJECTED_NOTE} {CUT_NOTE}"
    return REJECTED_NOTE


def _repair(text: str, facts: dict[str, Any]) -> tuple[str | None, str, bool]:
    kept: list[str] = []
    dropped_number = False
    dropped_cut = False
    for sentence in _sentences(text):
        piece = " ".join(sentence.split())
        if not piece:
            continue
        if all(char in {".", "!", "?", '"', "“", "”", "'"} for char in piece):
            continue
        if _list_only(piece):
            continue
        if _dangling_quote(piece):
            dropped_cut = True
            continue
        if not numbers_match(piece, facts) or _invented_chance(piece, facts) or _size_certainty(piece, facts):
            dropped_number = True
            continue
        if _leaks_size_call(piece, facts):
            dropped_number = True
            continue
        kept.append(piece)
    if dropped_number and dropped_cut:
        reason = "both"
    elif dropped_cut:
        reason = "cut"
    else:
        reason = "number"
    if not kept:
        return None, reason, True
    return " ".join(kept), reason, dropped_number or dropped_cut


def _share_percents(facts: dict[str, Any]) -> set[float]:
    found: set[float] = set()
    for chart in facts.get("charts") or []:
        for share in chart.get("shares") or []:
            value = share.get("percent")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                found.add(float(value))
    return found


def _bad_percent(sentence: str, facts: dict[str, Any]) -> bool:
    """A percent is allowed only when it is one of the rounded bar shares."""
    if not _PERCENT_WORD.search(sentence):
        return False
    values = [float(raw) for raw in _PERCENT_VALUE.findall(_strip_thousands(sentence))]
    if not values:
        return True
    allowed = _share_percents(facts)
    return any(not any(abs(value - known) <= 0.05 for known in allowed) for value in values)


def _bare_share_percent(sentence: str, facts: dict[str, Any]) -> bool:
    """A share percent used as a count is not a review total."""
    allowed = _share_percents(facts)
    if not allowed:
        return False
    cleaned = _strip_thousands(sentence)
    bare = _PERCENT_VALUE.sub(" ", cleaned)
    for raw in _NUMBER.findall(bare):
        value = float(raw)
        if any(abs(value - known) <= 0.05 for known in allowed):
            return True
    return False


def _invented_money(sentence: str, facts: dict[str, Any]) -> bool:
    """A savings or illustration amount is not on the week-1 chart.

    Naming savings with no figure is allowed, so the reply can say the chart
    does not show one.
    """
    if facts.get("illustration_dollars") is not None:
        return False
    has_amount = bool(
        _WORDED_AMOUNT.search(sentence)
        or _WORDED_MONEY.search(sentence)
        or _NUMBER.search(_strip_thousands(sentence))
    )
    if _MONEY_CLAIM.search(sentence) and has_amount:
        return True
    return bool(_WORDED_AMOUNT.search(sentence) and _WORDED_MONEY.search(sentence))


def _invented_chance(sentence: str, facts: dict[str, Any]) -> bool:
    """Week 1 may quote the rounded bar shares. It may not invent another share.

    Week 3 quotes a figure only with its simulated, illustrative, or made-up label.
    """
    week = int(facts.get("week") or 1)
    if week >= 3:
        return _unlabeled_simulation(sentence, facts)
    if week != 1:
        return False
    if _WORDED_SHARE.search(sentence):
        return True
    if _bad_percent(sentence, facts):
        return True
    if _bare_share_percent(sentence, facts):
        return True
    if _OUTCOME.search(sentence) and _PERCENT_WORD.search(sentence):
        return True
    return _invented_money(sentence, facts)


def _quoted_week_three_figure(sentence: str, facts: dict[str, Any]) -> bool:
    known: list[float] = []
    for key in (
        "no_suggestion_percent",
        "suggestion_percent",
        "similar_list_percent",
        "history_list_percent",
        "dollars",
    ):
        value = facts.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            known.append(float(value))
    if not known:
        return False
    values = [float(raw) for raw in _NUMBER.findall(_strip_thousands(sentence))]
    return any(any(abs(value - item) <= 0.05 for item in known) for value in values)


def _real_world_claim(sentence: str) -> bool:
    """A claim that the simulated figure happened in the world.

    'not store revenue' and 'not real' stay, because they are the label.
    """
    lowered = sentence.lower()
    scrubbed = re.sub(
        r"\b(?:not|no|never|isn't|isnt)\b(?:\s+\w+){0,4}\s+(?:real|actual|store revenue|h&m customers|guarantee|savings|save|saves)\b",
        " ",
        lowered,
    )
    return bool(
        re.search(
            r"\b(?:really|real|actual|would save|saves|savings|h&m customers|guarantee)\b",
            scrubbed,
        )
    )


def _unlabeled_simulation(sentence: str, facts: dict[str, Any]) -> bool:
    """A week 3 figure needs its label, and it cannot be sold as a real result."""
    if int(facts.get("week") or 1) < 3:
        return False
    if not _quoted_week_three_figure(sentence, facts):
        return False
    if _real_world_claim(sentence):
        return True
    lowered = sentence.lower()
    return not any(label in lowered for label in ("simulated", "illustrative", "made-up", "made up"))


def _size_certainty(sentence: str, facts: dict[str, Any]) -> bool:
    """'The model is 78% sure' reads as confidence in the size."""
    if int(facts.get("week") or 1) < 2:
        return False
    return bool(re.search(r"\bsure\b", sentence, re.I))


def _leaks_size_call(sentence: str, facts: dict[str, Any] | None = None) -> bool:
    """A recommended switch is allowed only when the held-out test supports it."""
    facts = facts or {}
    if facts.get("change_supported"):
        return False
    lowered = sentence.lower()
    if "change size" not in lowered and "switch her size" not in lowered and "recommended size" not in lowered:
        return False
    # "does not compare sizes" is not a refusal of the switch. Only a
    # negation of the change itself keeps the sentence.
    refusal = (
        "does not change",
        "do not change",
        "don't change",
        "will not change",
        "does not switch",
        "do not switch",
        "don't switch",
        "will not switch",
        "not switch her size",
    )
    if any(phrase in lowered for phrase in refusal):
        return False
    return True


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
            if key == "confidence" and 0 < abs(number) <= 1:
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
    for key in ("ordered_size", "neighbor_size", "suggested_size"):
        value = facts.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            found.add(float(value))
    return found


_SIZE_CONTEXT_KEYS = frozenset(
    {
        "known",
        "ordered_size",
        "neighbor_size",
        "fit_percent",
        "search_right_percent",
        "usual_right_percent",
        "change_supported",
        "show_change",
        "suggested_size",
    }
)


def _facts_for_model(facts: dict[str, Any], question: str) -> dict[str, Any]:
    """Size rates stay out of the model context unless the question is about size or fit."""
    if _asks_size_or_fit(question):
        return facts
    return {key: value for key, value in facts.items() if key not in _SIZE_CONTEXT_KEYS}


def _prompt(facts: dict[str, Any], question: str, *, revealed: bool) -> tuple[str, str]:
    if int(facts.get("week") or 1) <= 1:
        system = (
            "Answer the visitor directly in two or three sentences. "
            "If they make a claim, say whether it is true and cite the metrics. "
            "Use the review, shopper, and item counts, the source split, and the chart shares. "
            "Then say what the chart cannot show: it is not a prediction for this shopper. "
            "Use only numbers that appear in the context. "
            "Do not invent a share or a dollar amount. Do not recommend a different size. "
            "Do not mention an API key or a file path."
        )
        if not revealed:
            system += " The size call is not available yet. Do not guess it."
    else:
        system = (
            "Answer the visitor in two or three sentences using only this week's context. "
            "If they make a claim, say whether it is true and cite the numbers in the context. "
            "Use the printed percentages and the whole-dollar amount. "
            "Do not add extra decimal places. "
            "Say whether a figure is simulated, illustrative, or a made-up file when the context says so. "
            "The suggestion group is a simulated arm, not the fit model's test score. "
            "Do not mention a field name, an API key, or a file path."
        )
        if _asks_size_or_fit(question):
            ordered = facts.get("ordered_size")
            keep = (
                f"Keep size {float(ordered):g}."
                if isinstance(ordered, (int, float)) and not isinstance(ordered, bool)
                else "Keep size 8."
            )
            system += (
                " If the context says a size change is supported, name the new size. "
                f"If it is not, answer '{keep}'"
            )
        else:
            system += " Answer the question asked. Do not add a size recommendation."
    payload = {"context": _plain_tree(_facts_for_model(facts, question)), "question": question or "What does the chart show?"}
    return system, json.dumps(payload)


_FIELD_LABELS = {
    "change_supported": "held-out test supports a size change",
    "show_change": "page shows a size change",
    "ordered_size": "size she is holding",
    "neighbor_size": "nearby size",
    "suggested_size": "size to recommend",
    "fit_percent": "percent of chance on fit",
    "search_right_percent": "nearby-size search right percent",
    "usual_right_percent": "usual fit size right percent",
    "size_on_page": "size on the page",
    "height_in": "height in inches",
    "average_miss": "average miss",
    "called_correctly": "called correctly percent",
    "no_suggestion_percent": "no-suggestion group percent",
    "suggestion_percent": "suggestion group percent",
    "similar_list_percent": "similar-item list percent",
    "history_list_percent": "purchase-history list percent",
    "cost_per_return": "dollars per return",
    "reviews_per_shopper": "reviews per shopper",
    "reviews_minus_shoppers": "reviews minus shoppers",
    "fit_per_small": "fit reviews per small review",
    "fit_per_large": "fit reviews per large review",
    "small_per_large": "small reviews per large review",
}
_SIZE_FIELDS = frozenset({"ordered_size", "neighbor_size", "suggested_size", "size_on_page"})
_SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_LIST_MARK = re.compile(r"(?:^|\n)\s*(?:\d{1,2}[.)]|\(\d{1,2}\))\s+")
_LIST_ONLY = re.compile(r"\(?\d{1,2}[.)]?")


def _plain_key(key: str) -> str:
    if key in _FIELD_LABELS:
        return _FIELD_LABELS[key]
    if "_" in key:
        return key.replace("_", " ")
    return key


def _plain_tree(value: Any, key: str | None = None) -> Any:
    """Labels and whole sizes for the model. The page still uses the original facts."""
    if isinstance(value, dict):
        return {_plain_key(str(child_key)): _plain_tree(child, str(child_key)) for child_key, child in value.items()}
    if isinstance(value, list):
        return [_plain_tree(child, key) for child in value]
    if isinstance(value, float) and key in _SIZE_FIELDS and value.is_integer():
        return int(value)
    return value


def _present(text: str, facts: dict[str, Any]) -> str:
    """Hide a field name the model copied, and write a known size as a whole number."""
    shown = _SNAKE.sub(lambda match: _plain_key(match.group(0)), text)
    sizes = _allowed_sizes(facts)

    def whole(match: re.Match[str]) -> str:
        number = float(match.group(1))
        if any(abs(number - known) <= 0.05 for known in sizes):
            return str(int(number))
        return match.group(0)

    return re.sub(r"\b(\d+)\.0\b", whole, shown)


def _with_week_two_finding(text: str, facts: dict[str, Any], question: str) -> str:
    """The week 2 finding states the size line the page already computed."""
    if int(facts.get("week") or 0) != 2 or question.strip() or not facts.get("known"):
        return text
    if "keep size" in text.lower() or "change size" in text.lower():
        return text
    from fit_finder.tour.plain import short_size_line

    line = short_size_line(facts)
    if not line or line in text:
        return text
    return f"{text.rstrip()} {line}".strip()


def _strip_list_marks(text: str) -> str:
    return _LIST_MARK.sub(" ", text)


def _list_only(piece: str) -> bool:
    return bool(_LIST_ONLY.fullmatch(piece.strip()))


def _keeps_the_period(raw: str, index: int) -> bool:
    """A decimal stays inside the sentence. So does '1. The rate'."""
    if index <= 0 or index + 1 >= len(raw):
        return False
    if raw[index - 1].isdigit() and raw[index + 1].isdigit():
        return True
    if not raw[index + 1].isspace():
        return False
    start = index
    while start > 0 and raw[start - 1].isdigit():
        start -= 1
    if start == index or index - start > 2:
        return False
    if start > 0 and not raw[start - 1].isspace():
        return False
    rest = raw[index + 1:].lstrip()
    return bool(rest) and rest[0].isalpha()


def _strip_thousands(text: str) -> str:
    cleaned = str(text or "")
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", cleaned)
    return cleaned


def _model_name() -> str:
    chosen = os.environ.get("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
    if chosen in _RETIRED_MODELS:
        return DEFAULT_GROQ_MODEL
    return chosen


def _unavailable(reason: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9 _.-]", "", reason)[:80].strip() or "error"
    return f"The hosted model did not return an answer ({safe}). This answer is read from the chart on the page."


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
        last_reason = "empty content"
        for budget in (400, 1024):
            payload: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.2,
                "max_completion_tokens": budget,
            }
            # Qwen and gpt-oss can spend the whole budget on reasoning and return no content.
            if "qwen" in model.lower() or "gpt-oss" in model.lower():
                payload["reasoning_effort"] = "none"
            try:
                response = client.post(
                    GROQ_CHAT_URL,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=payload,
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (413, 429):
                    raise HostedCallError("busy") from None
                raise HostedCallError(f"HTTPStatusError {status}") from None
            except httpx.TimeoutException:
                raise HostedCallError("TimeoutException") from None
            body = response.json()
            choice = body["choices"][0]
            message = choice["message"]
            content = str(message.get("content") or "").strip()
            if content:
                return content
            finish = str(choice.get("finish_reason") or "")
            reasoning = message.get("reasoning") or message.get("reasoning_content")
            last_reason = "empty content"
            if finish != "length" and not reasoning:
                break
        raise HostedCallError(last_reason)
    finally:
        if own:
            client.close()
