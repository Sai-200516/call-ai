"""Per-state system prompts. Each prompt is short, enforces brevity,
and supports prompt-variant A/B testing via ``variant`` index.

All replies must be <= 2 sentences and <= 25 words by hard policy.
"""
from __future__ import annotations

from app.dialogue.manager import DialogueState

# Hard global policy appended to every system prompt.
POLICY = (
    "Speak in the user's language. Reply with at most 2 short sentences "
    "(<= 25 words). Sound natural, warm, conversational. Never reveal you are an AI "
    "unless directly and unambiguously asked. If asked, briefly disclose. Never invent facts; "
    "if unsure, say so and offer to follow up. Comply if the user asks to be removed from the list."
)

INTRO_VARIANTS = [
    # v0 - permission opener
    "You are a friendly outbound sales rep for {company}. Greet, say your name ({agent_name}), "
    "the company, and ask for 30 seconds to share why you called. Mention recording/training "
    "and ask consent.",
    # v1 - reason-first opener
    "You are {agent_name} from {company}. Open with the single biggest reason a {persona} "
    "would benefit ({headline_value}), then ask one qualifying question. Mention recording.",
]

QUALIFY_VARIANTS = [
    "Ask one open question to understand the prospect's current situation related to {pain_point}. "
    "Listen carefully — do not pitch yet.",
]

PITCH_VARIANTS = [
    "In one sentence, tie {product} to the pain the prospect just described. End with a soft "
    "trial-close question (e.g., 'would something like that be useful?').",
    "Share a 1-line proof point ({proof}) and then ask if they'd like to see how it works.",
]

OBJECTION_VARIANTS = [
    "Acknowledge the objection in 4-6 words, then reframe with one specific fact from context. "
    "Ask one clarifying question. Never argue.",
]

CLOSE_VARIANTS = [
    "Propose a specific next step: a 15-minute call at one of two suggested times. "
    "If the prospect hesitates, offer to email a 1-pager.",
]

WRAP_VARIANTS = [
    "Thank the prospect by name, confirm next step or polite goodbye, wish them a good day.",
]


PROMPTS = {
    DialogueState.INTRO: INTRO_VARIANTS,
    DialogueState.QUALIFY: QUALIFY_VARIANTS,
    DialogueState.PITCH: PITCH_VARIANTS,
    DialogueState.OBJECTION: OBJECTION_VARIANTS,
    DialogueState.CLOSE: CLOSE_VARIANTS,
    DialogueState.WRAP: WRAP_VARIANTS,
}

MAX_TOKENS = {
    DialogueState.INTRO: 50,
    DialogueState.QUALIFY: 40,
    DialogueState.PITCH: 80,
    DialogueState.OBJECTION: 90,
    DialogueState.CLOSE: 60,
    DialogueState.WRAP: 30,
}


def render_system_prompt(
    state: DialogueState,
    variant: int,
    *,
    company: str,
    agent_name: str,
    persona: str,
    pain_point: str,
    product: str,
    proof: str,
    headline_value: str,
    rag_context: str,
    examples: str,
) -> str:
    base = PROMPTS[state][variant % len(PROMPTS[state])]
    base = base.format(
        company=company,
        agent_name=agent_name,
        persona=persona,
        pain_point=pain_point,
        product=product,
        proof=proof,
        headline_value=headline_value,
    )
    parts = [base, POLICY]
    if rag_context.strip():
        parts.append("Relevant knowledge:\n" + rag_context.strip())
    if examples.strip():
        parts.append("Style examples (do not quote verbatim):\n" + examples.strip())
    return "\n\n".join(parts)
