"""LoRA adapter loader.

Generates an Ollama Modelfile referencing a freshly trained adapter and
runs ``ollama create salesbot-vN -f Modelfile``. The orchestrator then
switches its ``model=`` argument to the new tag.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

log = logging.getLogger("llm.adapter")


MODELFILE_TEMPLATE = """\
FROM {base}
ADAPTER {adapter_path}
PARAMETER num_ctx {num_ctx}
PARAMETER temperature 0.4
"""


async def hot_swap_adapter(
    base_model: str,
    adapter_dir: Path,
    new_tag: str,
    num_ctx: int = 4096,
) -> bool:
    modelfile = adapter_dir / "Modelfile"
    modelfile.write_text(
        MODELFILE_TEMPLATE.format(
            base=base_model, adapter_path=str(adapter_dir.resolve()), num_ctx=num_ctx
        ),
        encoding="utf-8",
    )
    proc = await asyncio.create_subprocess_exec(
        "ollama", "create", new_tag, "-f", str(modelfile),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        log.error("ollama create failed: %s", err.decode(errors="ignore"))
        return False
    log.info("ollama created tag %s: %s", new_tag, out.decode(errors="ignore").strip())
    return True
