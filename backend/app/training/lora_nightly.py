"""Nightly QLoRA on Qwen2.5-3B (skeleton).

This is intentionally a skeleton that runs only when ``--run`` is passed
and the optional ``train`` extra is installed (``pip install -e .[train]``).
It selects supervisor-edited or 'won-deal' turns as positives and exports
a JSONL dataset, then runs unsloth + PEFT QLoRA. After training succeeds it
calls :func:`app.llm.adapter_loader.hot_swap_adapter` to register the new
Ollama tag and writes ``data/models/lora/active.txt`` so the orchestrator
picks it up on next reload.

To schedule on Windows: register a Task Scheduler job at 03:00 running
``python -m app.training.lora_nightly --run`` from the venv.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from app.config import get_settings
from app.llm.adapter_loader import hot_swap_adapter
from app.training import db

log = logging.getLogger("training.lora")

DATA_DIR = Path("./data/lora")
MIN_NEW_TURNS = 200


def export_dataset(out: Path) -> int:
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with db.session_scope() as s, out.open("w", encoding="utf-8") as f:
        # Pick turns where supervisor edited reply OR turn belongs to won call.
        won_call_ids = {c.id for c in s.query(db.CallRecord).filter(db.CallRecord.outcome.in_(["sale", "meeting_booked"]))}
        for t in s.query(db.Turn).filter(db.Turn.role == "assistant"):
            ideal = (t.edited_text or "").strip() or (t.text if t.call_id in won_call_ids else "")
            if not ideal:
                continue
            # Build a coarse context: previous user turn within same call.
            prev_user = (
                s.query(db.Turn)
                .filter(db.Turn.call_id == t.call_id, db.Turn.idx == (t.idx or 0) - 1)
                .one_or_none()
            )
            user_text = prev_user.text if prev_user else ""
            f.write(json.dumps({
                "system": f"You are a sales agent. State={t.state}.",
                "user": user_text,
                "assistant": ideal,
            }) + "\n")
            count += 1
    return count


async def run_training() -> int:
    settings = get_settings()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ds_path = DATA_DIR / f"dataset-{datetime.utcnow():%Y%m%d-%H%M}.jsonl"
    n = export_dataset(ds_path)
    if n < MIN_NEW_TURNS:
        log.info("Only %d turns exported; need %d. Skipping LoRA.", n, MIN_NEW_TURNS)
        return 0

    try:
        # Heavy imports gated to keep base install light.
        from unsloth import FastLanguageModel  # type: ignore
        from datasets import load_dataset  # type: ignore
        import torch  # type: ignore
    except Exception as e:
        log.error("Training extras not installed (%s). pip install -e .[train]", e)
        return 0

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="Qwen/Qwen2.5-3B-Instruct",
        max_seq_length=2048,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        bias="none", use_gradient_checkpointing="unsloth",
    )

    ds = load_dataset("json", data_files=str(ds_path), split="train")

    def _fmt(ex):
        msgs = [
            {"role": "system", "content": ex["system"]},
            {"role": "user", "content": ex["user"]},
            {"role": "assistant", "content": ex["assistant"]},
        ]
        return {"text": tokenizer.apply_chat_template(msgs, tokenize=False)}

    ds = ds.map(_fmt)

    from trl import SFTTrainer  # type: ignore

    trainer = SFTTrainer(
        model=model, tokenizer=tokenizer, train_dataset=ds,
        dataset_text_field="text", max_seq_length=2048,
        args=dict(per_device_train_batch_size=1, gradient_accumulation_steps=16,
                  learning_rate=2e-4, num_train_epochs=1, logging_steps=10,
                  output_dir=str(DATA_DIR / "out"), save_strategy="no",
                  optim="adamw_8bit", fp16=True, report_to="none"),
    )
    trainer.train()

    adapter_dir = DATA_DIR / f"adapter-{datetime.utcnow():%Y%m%d-%H%M}"
    model.save_pretrained_gguf(str(adapter_dir), tokenizer)

    new_tag = f"salesbot-{datetime.utcnow():%Y%m%d}"
    ok = await hot_swap_adapter(
        base_model=settings.ollama_model, adapter_dir=adapter_dir,
        new_tag=new_tag, num_ctx=settings.ollama_num_ctx,
    )
    if ok:
        (Path("./data/models/lora") / "active.txt").write_text(new_tag, encoding="utf-8")
        log.info("LoRA promoted: %s", new_tag)
        return 1
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    if not args.run:
        print("Dry run. Use --run to train.")
        return 0
    return asyncio.run(run_training())


if __name__ == "__main__":
    sys.exit(main())
