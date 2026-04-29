"""Hybrid intent classifier.

Tier 1: cheap regex/keyword. Returns a confident answer for ~70% of turns
in <0.1 ms.
Tier 2: single-shot Ollama classify(). Used only when Tier 1 says UNKNOWN.
"""
from __future__ import annotations

import re
from typing import Iterable

from app.dialogue.manager import Intent
from app.llm.ollama_client import OllamaClient


# Order matters: most specific first.
_RULES: list[tuple[Intent, list[str]]] = [
    (Intent.REMOVE_DNC, [
        r"\bdo not call\b", r"\bremove me\b", r"\bdon'?t call\b",
        r"\bunsubscribe\b", r"\bstop calling\b",
    ]),
    (Intent.NOT_INTERESTED, [
        r"\bnot interested\b", r"\bno thanks?\b", r"\bnot for me\b",
        r"\bwe'?re good\b", r"\balready have\b",
    ]),
    (Intent.OBJECTION_PRICE, [
        r"\btoo (expensive|costly|pricey)\b", r"\bprice\b", r"\bhow much\b",
        r"\bcan'?t afford\b", r"\bbudget\b", r"\bcost\b",
    ]),
    (Intent.OBJECTION_TIMING, [
        r"\bnot (a )?good time\b", r"\bbusy\b", r"\bcall back later\b",
        r"\bnext quarter\b", r"\bnext year\b", r"\btoo soon\b",
    ]),
    (Intent.OBJECTION_TRUST, [
        r"\bnever heard of\b", r"\bscam\b", r"\bproof\b", r"\breferences?\b",
        r"\bwho are you\b", r"\bcase stud(y|ies)\b",
    ]),
    (Intent.BOOK_MEETING, [
        r"\bschedule\b", r"\bbook\b", r"\bcalendar\b", r"\bmeeting\b",
        r"\b(tomorrow|next week|monday|tuesday|wednesday|thursday|friday)\b",
    ]),
    (Intent.INTERESTED, [
        r"\bsounds good\b", r"\bi'?m in\b", r"\btell me more\b", r"\binteresting\b",
        r"\bgo ahead\b", r"\bsure\b", r"\bok(ay)?\b",
    ]),
    (Intent.GOODBYE, [
        r"\bbye\b", r"\bgoodbye\b", r"\bgotta go\b", r"\btalk later\b",
        r"\bhang up\b",
    ]),
    (Intent.QUESTION, [r"\?$"]),
    (Intent.GREET, [r"^\s*(hi|hello|hey|good (morning|afternoon|evening))\b"]),
]


def _rule_match(text: str) -> Intent:
    t = text.strip().lower()
    if not t:
        return Intent.UNKNOWN
    for intent, patterns in _RULES:
        for p in patterns:
            if re.search(p, t):
                return intent
    return Intent.UNKNOWN


async def classify(text: str, llm: OllamaClient | None = None) -> Intent:
    intent = _rule_match(text)
    if intent != Intent.UNKNOWN or llm is None:
        return intent
    labels = [i.value for i in Intent if i != Intent.UNKNOWN]
    label = await llm.classify(text, labels)
    try:
        return Intent(label)
    except ValueError:
        return Intent.UNKNOWN


def labels() -> Iterable[str]:  # pragma: no cover
    return (i.value for i in Intent)
