"""Disable persistent conversation logging.

We *never* write transcript content to disk through the logging system.
This module installs a global filter that drops any LogRecord whose
``extra`` carries ``conversation=True``, and configures sane root logging.
"""
from __future__ import annotations

import logging
import sys


class _DropConversation(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # noqa: D401
        return not getattr(record, "conversation", False)


def install_nolog() -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s :: %(message)s")
    )
    handler.addFilter(_DropConversation())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    # Quiet noisy libs
    for n in ("httpx", "websockets", "uvicorn.access"):
        logging.getLogger(n).setLevel(logging.WARNING)
