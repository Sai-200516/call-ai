"""Few-shot example bank: CRUD + per-state retrieval by similarity."""
from __future__ import annotations

import asyncio

import numpy as np

from app.dialogue.manager import DialogueState
from app.rag.embed import Embedder
from app.training import db


class FewShotBank:
    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder

    async def add(self, state: DialogueState, customer_says: str, ideal_reply: str, why: str = "") -> int:
        vec = (await asyncio.to_thread(self.embedder.embed, [customer_says]))[0].tolist()
        with db.session_scope() as s:
            row = db.FewShot(
                state=state.value, customer_says=customer_says, ideal_reply=ideal_reply,
                why=why, embedding=vec,
            )
            s.add(row)
            s.flush()
            return int(row.id)

    async def top_k(self, state: DialogueState, customer_says: str, k: int = 3) -> list[tuple[str, str]]:
        qvec = (await asyncio.to_thread(self.embedder.embed, [customer_says]))[0]
        with db.session_scope() as s:
            rows = s.query(db.FewShot).filter(db.FewShot.state == state.value).all()
            scored: list[tuple[float, db.FewShot]] = []
            for r in rows:
                emb = np.asarray(r.embedding or [], dtype=np.float32)
                if emb.size != qvec.size:
                    continue
                sim = float(np.dot(qvec, emb) / (np.linalg.norm(qvec) * np.linalg.norm(emb) + 1e-9))
                scored.append((sim * (r.weight or 1.0), r))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [(r.customer_says, r.ideal_reply) for _, r in scored[:k]]

    def render(self, examples: list[tuple[str, str]]) -> str:
        if not examples:
            return ""
        return "\n".join(f"Customer: {q}\nYou: {a}" for q, a in examples)
