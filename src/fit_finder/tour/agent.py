"""Talk-back agent for one week of the tour.

The hosted model is Groq. The key is read from the environment and is never
written into a reply. CI and an unconfigured demo use the saved wording.
A reply that invents a number is replaced by that wording too.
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
FALLBACK_NOTE = "The hosted model is not connected, so this is the saved wording."
NUMBER_NOTE = "The hosted reply used a number that is not in this week's results, so this is the saved wording."
LONG_QUESTION_NOTE = "That question is too long to send. Try a shorter one."
MAX_QUESTION_CHARS = 500
_NUMBER = re.compile(r"(?<![A-Za-z])(\d+(?:\.\d+)?)")
_SIZE = re.compile(r"\bsize\s+(\d+(?:\.\d+)?)", re.I)


@dataclass(frozen=True)
class AgentReply:
    text: str
    fallback: bool
    note: str


def week_facts(week: int, walk: dict[str, Any] | None) -> dict[str, Any]:
    """Numbers the agent is allowed to say. Built from the walk, not from a model."""
    walk = walk or {}
    profile = walk.get("profile") or {}
    prediction = walk.get("prediction") or {}
    metrics = walk.get("metrics") or {}
    chosen = str(metrics.get("chosen_model") or "")
    test = (metrics.get("test") or {}).get(chosen) or {}
    experiment = walk.get("experiment") or {}
    facts: dict[str, Any] = {"week": int(week), "reviews": profile.get("rows")}
    if int(week) >= 2:
        facts["ordered_size"] = prediction.get("ordered_size")
        facts["suggested_size"] = prediction.get("recommended_size")
        facts["confidence"] = prediction.get("confidence")
    if int(week) >= 3:
        facts["average_miss"] = test.get("log_loss")
    if int(week) >= 4:
        facts["illustration_dollars"] = experiment.get("illustrative_dollars")
    return facts


def saved_wording(facts: dict[str, Any], question: str = "") -> str:
    """One plain answer that uses only the computed facts."""
    week = int(facts.get("week") or 1)
    asked = " ".join(str(question or "").split())
    if week == 1:
        rows = facts.get("reviews")
        base = (
            f"This week has {int(rows):,} public reviews."
            if rows is not None
            else "This week shows the public reviews."
        )
    elif week == 2:
        base = _size_line(facts)
    elif week == 3:
        miss = facts.get("average_miss")
        miss_bit = f" The average miss is {float(miss):.2f}." if miss is not None else ""
        base = (
            "A nearby size is a nudge to check, not a promise."
            f"{miss_bit} {_size_line(facts)}"
        )
    else:
        dollars = facts.get("illustration_dollars")
        money = f" The made-up shoppers illustrate ${float(dollars):,.0f}." if dollars is not None else ""
        base = f"{_size_line(facts)}{money} That is not money from a store."
    if not asked:
        return base
    return f"{base} Your question was noted. The numbers above are the ones this week computed."


def advise(
    facts: dict[str, Any],
    question: str = "",
    *,
    transport: Any = None,
    timeout: float = 15.0,
) -> AgentReply:
    """Ask Groq when a key is set. Otherwise, or on a bad reply, use the saved wording."""
    saved = saved_wording(facts, question)
    if len(str(question or "")) > MAX_QUESTION_CHARS:
        return AgentReply(saved, True, LONG_QUESTION_NOTE)
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return AgentReply(saved, True, FALLBACK_NOTE)
    model = os.environ.get("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
    try:
        draft = _complete(key, model, _prompt(facts, question), transport=transport, timeout=timeout)
    except Exception:
        return AgentReply(saved, True, FALLBACK_NOTE)
    if not str(draft or "").strip():
        return AgentReply(saved, True, FALLBACK_NOTE)
    if key in draft or "GROQ_API_KEY" in draft:
        return AgentReply(saved, True, FALLBACK_NOTE)
    if not numbers_match(draft, facts):
        return AgentReply(saved, True, NUMBER_NOTE)
    return AgentReply(draft.strip(), False, "")


def numbers_match(text: str, facts: dict[str, Any]) -> bool:
    """Every number in the reply has to be one of the computed facts."""
    allowed = _allowed_numbers(facts)
    cleaned = str(text or "")
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", cleaned)
    for raw in _NUMBER.findall(cleaned):
        value = float(raw)
        if not any(abs(value - known) <= 0.05 for known in allowed):
            return False
    sizes = {
        float(item)
        for key in ("ordered_size", "suggested_size")
        if isinstance((item := facts.get(key)), (int, float)) and not isinstance(item, bool)
    }
    for raw in _SIZE.findall(cleaned):
        value = float(raw)
        if not any(abs(value - known) <= 0.05 for known in sizes):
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
    for key, value in facts.items():
        if key == "week" or isinstance(value, bool) or value is None:
            continue
        if isinstance(value, (int, float)):
            number = float(value)
            found.add(number)
            found.add(round(number, 2))
            if 0 < abs(number) <= 1:
                found.add(round(number * 100))
            if number >= 1000:
                found.add(float(f"{number:.0f}"))
    return found


def _prompt(facts: dict[str, Any], question: str) -> tuple[str, str]:
    system = (
        "You explain one week of a size demo. Use only the numbers in the facts. "
        "Do not invent a count, a size, or a dollar amount. Two short sentences. "
        "Do not mention a vendor, a key, or a file path."
    )
    user = json.dumps({"facts": facts, "question": question or "State this week's finding."})
    return system, user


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
                "temperature": 0,
                "max_tokens": 300,
            },
        )
        response.raise_for_status()
        body = response.json()
        return str(body["choices"][0]["message"].get("content") or "")
    finally:
        if own:
            client.close()
