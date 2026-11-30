"""Saved logins for the password vault (kept on this device only, never synced) and password rules."""
from __future__ import annotations

import secrets
import string
from dataclasses import dataclass

from .errors import ValidationError

MIN_MASTER = 8  # characters in the master password
LOWER, UPPER, DIGITS, SYMBOLS = string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#$%^&*()-_=+[]{};:,.?"


@dataclass(frozen=True)
class Login:
    id: str
    title: str
    username: str = ""
    password: str = ""
    url: str = ""
    notes: str = ""
    updated: str = ""  # ISO time of the last change

    def validate(self) -> None:
        if not self.title.strip():
            raise ValidationError("Give it a name.")

    def matches(self, query: str) -> bool:
        q = query.strip().lower()
        return not q or any(q in field.lower() for field in (self.title, self.username, self.url, self.notes))


def check_master(master: str) -> None:
    if len(master) < MIN_MASTER:
        raise ValidationError("The master password needs at least 8 characters.")


def generate_password(length: int = 20, symbols: bool = True) -> str:
    """Random (secrets), with at least one of each kind it uses."""
    length = max(8, min(length, 128))
    kinds = [LOWER, UPPER, DIGITS] + ([SYMBOLS] if symbols else [])
    alphabet = "".join(kinds)
    while True:
        out = "".join(secrets.choice(alphabet) for _ in range(length))
        if all(any(c in kind for c in out) for kind in kinds):
            return out


def strength(password: str) -> int:
    """0 (very weak) to 4 (strong): length plus the kinds of characters used."""
    if not password:
        return 0
    kinds = sum(any(c in kind for c in password) for kind in (LOWER, UPPER, DIGITS)) + any(
        not c.isalnum() for c in password)
    score = (len(password) >= 8) + (len(password) >= 12) + (len(password) >= 16) + (kinds >= 3)
    return max(0, min(4, score - (len(set(password)) < 5)))
