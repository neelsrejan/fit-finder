"""Plain glosses sit beside a number. They never replace it."""

from __future__ import annotations


def beside(number: str, gloss: str) -> tuple[str, str]:
    """Return the original number text and a separate gloss sentence."""
    return str(number), str(gloss)
