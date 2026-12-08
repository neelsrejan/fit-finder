"""Answer a retailer question from the numbers already on the page.

`answer` is the deterministic fallback. It branches on the question.
`grounded_reply` may ask a hosted model, then keeps that draft only when it
stays on this page's label and numbers. Otherwise the fallback is shown.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable

PROXY_CLOSER = "This reply uses only the numbers on this page."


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


def _finish(parts: list[str]) -> str:
    parts.append(PROXY_CLOSER)
    return " ".join(parts)


def _asks_to_turn_on(text: str) -> bool:
    return bool(re.search(r"\b(turn on|switch on|enable|should we)\b", text)) and bool(re.search(r"\bwarn", text))


def _turn_on(facts: dict) -> str:
    savings = {name: facts["arms"][name]["savings"] for name in ("B", "C")}
    best = max(savings, key=savings.get)
    other = "C" if best == "B" else "B"
    model = "logistic" if best == "B" else "LightGBM"
    best_arm = facts["arms"][best]
    base = facts["arms"]["A"]["proxy_return_rate"]
    if savings[best] <= 0:
        lead = (
            f"No. Do not turn on fit warnings. At the knobs on this page, "
            f"group {best} ({model}) net savings are {_money(savings[best])}."
        )
    else:
        lead = (
            f"Yes. Turn on fit warnings from the {model} model, group {best}. "
            f"At the knobs on this page its net savings are {_money(savings[best])}, "
            f"compared with {_money(savings[other])} for group {other}."
        )
    return _finish(
        [
            lead,
            (
                f"Group {best} {facts['label']} is {_pct(best_arm['proxy_return_rate'])}, "
                f"against {_pct(base)} with no warning."
            ),
            f"{facts['banner']}. The threshold on the page is {facts['threshold']:.2f}.",
        ]
    )


def _rates(facts: dict) -> str:
    return _finish(
        [
            f"{facts['banner']}.",
            _arm_sentence(facts, "A"),
            _arm_sentence(facts, "B"),
            _arm_sentence(facts, "C"),
            (
                f"The threshold on the page is {facts['threshold']:.2f}. "
                "Group A is the test-set bad-fit share because that arm sends no warning."
            ),
        ]
    )


def answer(question: str, facts: dict) -> str:
    """Deterministic reply. The branch follows the question, not a fixed paragraph."""
    lowered = (question or "").strip().lower()
    if _asks_to_turn_on(lowered):
        return _turn_on(facts)
    if re.search(r"\b(log loss|accuracy|model|logistic|lightgbm|majority|baseline)\b", lowered):
        chosen = facts["chosen_model"]
        row = facts["test"][chosen]
        parts = [
            (
                f"The chosen model is {chosen}, selected by lowest validation log loss after calibration. "
                f"On the test split its log loss is {row['log_loss']:.4f} and its accuracy is {row['accuracy']:.4f}."
            )
        ]
        for name in ("majority", "logistic", "lightgbm"):
            metric = facts["test"][name]
            parts.append(f"{name} test log loss {metric['log_loss']:.4f}, accuracy {metric['accuracy']:.4f}.")
        parts.append(f"Rates on this page are the {facts['label']}.")
        return _finish(parts)
    if re.search(r"\b(confusion|precision|recall|f1)\b", lowered):
        majority = facts["confusion"]["models"]["majority"]["per_class"]
        return _finish(
            [
                (
                    "The majority baseline predicts the common class for every test row, "
                    f"so small recall is {majority['small']['recall']:.0f} and large recall is {majority['large']['recall']:.0f}."
                ),
                f"Rates on this page are the {facts['label']}.",
            ]
        )
    if re.search(r"\b(importance|feature|permutation)\b", lowered):
        top = facts["importance"][0]
        return _finish(
            [
                (
                    f"Permutation importance for {facts['chosen_model']} ranks {top['feature']} first, "
                    f"with a log loss increase of {top['log_loss_increase']:.4f}."
                ),
                f"Rates on this page are the {facts['label']}.",
            ]
        )
    if re.search(r"\b(missing|quality|modcloth|rent)\b", lowered):
        gap = facts["rating_gap"]
        if isinstance(gap, float):
            line = (
                "Missing shares are split by Rent the Runway and ModCloth on the data-quality panel. "
                f"Satisfaction uses only the Rent the Runway rating gap of {gap:.2f} "
                "between fit reviews and bad-fit reviews."
            )
        else:
            line = "Missing shares are split by Rent the Runway and ModCloth on the data-quality panel."
        return _finish([line, f"Rates on this page are the {facts['label']}."])
    if re.search(r"\b(sav|dollar|cost|assumption|follow)\b", lowered):
        parts = [facts["formula"] + "."]
        for name in ("B", "C"):
            parts.append(f"At the knobs on the page, group {name} net savings are {_money(facts['arms'][name]['savings'])}.")
        parts.append("Those knobs are labeled assumption/placeholder, not measured.")
        parts.append(f"Rates on this page are the {facts['label']}.")
        return _finish(parts)
    if re.search(r"\b(power|shoppers per arm|sample size)\b", lowered):
        return _finish(
            [
                f"Shoppers per arm to detect a 2 point drop from group A: {facts['shoppers_per_arm_for_2_points']:,}.",
                f"Rates on this page are the {facts['label']}.",
            ]
        )
    if re.search(r"\b(proxy|warning|threshold|group|arm|replay|return)\b", lowered):
        return _rates(facts)
    return _finish(
        [
            "The page does not have a separate figure for that question.",
            _rates(facts).split(PROXY_CLOSER)[0].strip(),
        ]
    )


def _flatten_numbers(value: Any, found: list[float]) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        found.append(float(value))
        return
    if isinstance(value, dict):
        for item in value.values():
            _flatten_numbers(item, found)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _flatten_numbers(item, found)


def _allowed_numbers(facts: dict) -> list[float]:
    found: list[float] = []
    _flatten_numbers(facts, found)
    extra: list[float] = []
    for number in found:
        extra.append(number * 100)
        extra.append(round(number * 100, 1))
        extra.append(round(number, 2))
        extra.append(round(number, 4))
    return found + extra


def _numbers_stay_on_the_page(text: str, facts: dict) -> bool:
    allowed = _allowed_numbers(facts)
    cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", text or "")
    for match in re.findall(r"\d+(?:\.\d+)?", cleaned):
        number = float(match)
        if number in {0.0, 1.0, 2.0, 3.0, 95.0}:
            continue
        if not any(abs(number - candidate) <= 0.05 + 1e-9 for candidate in allowed):
            return False
    return True


def _draft_is_grounded(draft: str, facts: dict) -> bool:
    if not isinstance(draft, str) or facts["label"] not in draft:
        return False
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if "GROQ_API_KEY" in draft or (key and key in draft):
        return False
    return _numbers_stay_on_the_page(draft, facts)


Complete = Callable[[str, dict], str]


def grounded_reply(question: str, facts: dict, complete: Complete | None = None) -> str:
    """Prefer a grounded model draft. Any other result is the question-specific fallback."""
    fallback = answer(question, facts)
    if complete is None and not os.environ.get("GROQ_API_KEY", "").strip():
        return fallback
    try:
        draft = complete(question, facts) if complete is not None else _hosted(question, facts)
    except Exception:
        return fallback
    if _draft_is_grounded(draft, facts):
        return draft.strip()
    return fallback


def _hosted(question: str, facts: dict) -> str:
    import httpx

    from fit_finder.tour.agent import GROQ_CHAT_URL, _model_name

    key = os.environ.get("GROQ_API_KEY", "").strip()
    payload = {
        "model": _model_name(),
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer the visitor's question in two or three sentences. "
                    f"Use only the numbers in the context. Call the rate '{facts['label']}'. "
                    "Do not invent a figure. Do not mention an API key."
                ),
            },
            {"role": "user", "content": f"Question: {question}\nContext: {facts}"},
        ],
        "temperature": 0.2,
        "max_completion_tokens": 400,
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
    return str(response.json()["choices"][0]["message"].get("content") or "").strip()
