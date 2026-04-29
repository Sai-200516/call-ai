"""Thompson-sampling bandit over PromptVariant rows.

Each script slot (e.g., 'intro', 'pitch', 'objection') has N variants.
We sample Beta(wins, losses) per variant per slot and pick the argmax.
After call outcome is known, we update wins/losses.
"""
from __future__ import annotations

import random
from datetime import datetime

from app.training import db


WIN_OUTCOMES = {"meeting_booked", "sale", "interested", "callback"}


def pick_variants(slots: list[str], n_variants_per_slot: int, min_traffic: float = 0.05) -> dict[str, int]:
    """Return {slot: variant_idx} chosen by Thompson sampling.

    Ensures every variant retains ``min_traffic`` floor probability.
    """
    chosen: dict[str, int] = {}
    with db.session_scope() as s:
        for slot in slots:
            best_idx, best_score = 0, -1.0
            samples = []
            for i in range(n_variants_per_slot):
                row = s.query(db.PromptVariant).filter_by(slot=slot, variant_idx=i).one_or_none()
                if row is None:
                    row = db.PromptVariant(slot=slot, variant_idx=i, wins=1, losses=1)
                    s.add(row); s.flush()
                samples.append(random.betavariate(row.wins, row.losses))
            # Floor: with prob = min_traffic*N, pick uniformly random
            if random.random() < min_traffic * n_variants_per_slot:
                chosen[slot] = random.randrange(n_variants_per_slot)
            else:
                chosen[slot] = max(range(n_variants_per_slot), key=lambda i: samples[i])
    return chosen


def update(slot_variants: dict[str, int], outcome: str) -> None:
    win = outcome in WIN_OUTCOMES
    with db.session_scope() as s:
        for slot, idx in slot_variants.items():
            row = s.query(db.PromptVariant).filter_by(slot=slot, variant_idx=idx).one_or_none()
            if row is None:
                row = db.PromptVariant(slot=slot, variant_idx=idx, wins=1, losses=1)
                s.add(row); s.flush()
            if win:
                row.wins += 1
            else:
                row.losses += 1
            row.last_used_at = datetime.utcnow()
