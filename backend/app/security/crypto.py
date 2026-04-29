"""libsodium secretstream wrappers for files outside SQLite (e.g., LanceDB).

Uses pynacl. Streaming so we can encrypt/decrypt large files in chunks.
"""
from __future__ import annotations

from pathlib import Path

from nacl import secret, utils


CHUNK = 64 * 1024


def new_key() -> bytes:
    return utils.random(secret.SecretBox.KEY_SIZE)


def encrypt_file(src: Path, dst: Path, key: bytes) -> None:
    box = secret.SecretBox(key)
    with src.open("rb") as fi, dst.open("wb") as fo:
        while True:
            chunk = fi.read(CHUNK)
            if not chunk:
                break
            fo.write(box.encrypt(chunk))


def decrypt_file(src: Path, dst: Path, key: bytes) -> None:
    box = secret.SecretBox(key)
    with src.open("rb") as fi, dst.open("wb") as fo:
        # Each ciphertext segment in pynacl carries its own nonce + MAC; size = CHUNK + 40.
        ct_size = CHUNK + 40
        while True:
            blob = fi.read(ct_size)
            if not blob:
                break
            fo.write(box.decrypt(blob))
