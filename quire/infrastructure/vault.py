"""The vault on disk: scrypt turns the master password into a key, AES-256-GCM seals the logins.
The file sits beside the database (`quire.vault` next to `quire.db`), readable by this user only, and is never synced."""
from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

NONCE = 12


class ScryptAesGcm:
    def __init__(self, n: int = 2 ** 16, r: int = 8, p: int = 1):
        self.n, self.r, self.p = n, r, p  # 2^16 x 8 = 64 MB, ~0.2 s: slow for guessers, fine to unlock

    def new_salt(self, size: int) -> bytes:
        return secrets.token_bytes(size)

    def derive(self, master: str, salt: bytes) -> bytes:
        return hashlib.scrypt(master.encode("utf-8"), salt=salt, n=self.n, r=self.r, p=self.p,
                              maxmem=256 * 1024 * 1024, dklen=32)

    def seal(self, key: bytes, plain: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(NONCE)
        return nonce + AESGCM(key).encrypt(nonce, plain, b"quire-vault")

    def open(self, key: bytes, sealed: bytes) -> bytes:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        try:
            return AESGCM(key).decrypt(sealed[:NONCE], sealed[NONCE:], b"quire-vault")
        except (InvalidTag, ValueError):
            raise ValueError("wrong key or damaged vault") from None


class VaultFileOnDisk:
    def __init__(self, path: Path):
        self.path = Path(path)

    def read(self) -> bytes | None:
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    def write(self, data: bytes) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".partial")
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        partial.replace(self.path)  # never half a vault


class MemoryVaultFile:
    """Tests and --demo: nothing on disk."""

    def __init__(self):
        self.data: bytes | None = None

    def read(self) -> bytes | None:
        return self.data

    def write(self, data: bytes) -> None:
        self.data = data
