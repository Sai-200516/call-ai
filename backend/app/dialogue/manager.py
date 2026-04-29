"""Sales-call FSM.

States: INTRO -> QUALIFY -> PITCH <-> OBJECTION -> CLOSE -> WRAP

Transitions are intent-driven (see intents.py). The manager is purely
deterministic; the LLM provides the words, not the routing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DialogueState(str, Enum):
    INTRO = "intro"
    QUALIFY = "qualify"
    PITCH = "pitch"
    OBJECTION = "objection"
    CLOSE = "close"
    WRAP = "wrap"


class Intent(str, Enum):
    GREET = "greet"
    QUESTION = "question"
    INTERESTED = "interested"
    OBJECTION_PRICE = "obj_price"
    OBJECTION_TIMING = "obj_timing"
    OBJECTION_TRUST = "obj_trust"
    OBJECTION_GENERIC = "obj_generic"
    NOT_INTERESTED = "not_interested"
    REMOVE_DNC = "remove_dnc"
    BOOK_MEETING = "book_meeting"
    GOODBYE = "goodbye"
    UNKNOWN = "unknown"


# Transition table. Missing entries fall through to current state.
TRANSITIONS: dict[DialogueState, dict[Intent, DialogueState]] = {
    DialogueState.INTRO: {
        Intent.GREET: DialogueState.QUALIFY,
        Intent.QUESTION: DialogueState.QUALIFY,
        Intent.INTERESTED: DialogueState.PITCH,
        Intent.NOT_INTERESTED: DialogueState.WRAP,
        Intent.REMOVE_DNC: DialogueState.WRAP,
        Intent.GOODBYE: DialogueState.WRAP,
    },
    DialogueState.QUALIFY: {
        Intent.INTERESTED: DialogueState.PITCH,
        Intent.OBJECTION_PRICE: DialogueState.OBJECTION,
        Intent.OBJECTION_TIMING: DialogueState.OBJECTION,
        Intent.OBJECTION_TRUST: DialogueState.OBJECTION,
        Intent.OBJECTION_GENERIC: DialogueState.OBJECTION,
        Intent.NOT_INTERESTED: DialogueState.WRAP,
        Intent.REMOVE_DNC: DialogueState.WRAP,
        Intent.BOOK_MEETING: DialogueState.CLOSE,
        Intent.GOODBYE: DialogueState.WRAP,
    },
    DialogueState.PITCH: {
        Intent.OBJECTION_PRICE: DialogueState.OBJECTION,
        Intent.OBJECTION_TIMING: DialogueState.OBJECTION,
        Intent.OBJECTION_TRUST: DialogueState.OBJECTION,
        Intent.OBJECTION_GENERIC: DialogueState.OBJECTION,
        Intent.INTERESTED: DialogueState.CLOSE,
        Intent.BOOK_MEETING: DialogueState.CLOSE,
        Intent.NOT_INTERESTED: DialogueState.WRAP,
        Intent.GOODBYE: DialogueState.WRAP,
    },
    DialogueState.OBJECTION: {
        Intent.INTERESTED: DialogueState.CLOSE,
        Intent.BOOK_MEETING: DialogueState.CLOSE,
        Intent.NOT_INTERESTED: DialogueState.WRAP,
        Intent.OBJECTION_PRICE: DialogueState.OBJECTION,
        Intent.OBJECTION_TIMING: DialogueState.OBJECTION,
        Intent.QUESTION: DialogueState.PITCH,
        Intent.GOODBYE: DialogueState.WRAP,
    },
    DialogueState.CLOSE: {
        Intent.NOT_INTERESTED: DialogueState.OBJECTION,
        Intent.OBJECTION_PRICE: DialogueState.OBJECTION,
        Intent.OBJECTION_TIMING: DialogueState.OBJECTION,
        Intent.BOOK_MEETING: DialogueState.WRAP,
        Intent.GOODBYE: DialogueState.WRAP,
    },
    DialogueState.WRAP: {},
}


@dataclass
class CallContext:
    company: str = "Acme"
    agent_name: str = "Riley"
    persona: str = "operations manager"
    pain_point: str = "manual scheduling overhead"
    product: str = "our scheduling automation"
    proof: str = "customers save 8 hours per week on average"
    headline_value: str = "cut admin time in half"
    consent_persist: bool = False
    objection_count: int = 0
    turn_index: int = 0
    history: list[dict] = field(default_factory=list)  # [{role, content}]


class DialogueManager:
    def __init__(self, ctx: CallContext) -> None:
        self.state = DialogueState.INTRO
        self.ctx = ctx

    def step(self, intent: Intent) -> DialogueState:
        if intent.value.startswith("obj_"):
            self.ctx.objection_count += 1
        next_state = TRANSITIONS.get(self.state, {}).get(intent, self.state)
        # Safety: too many objections -> wrap
        if self.ctx.objection_count >= 3 and next_state != DialogueState.WRAP:
            next_state = DialogueState.WRAP
        self.state = next_state
        return self.state
