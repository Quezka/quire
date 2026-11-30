from __future__ import annotations

import json
import secrets
from dataclasses import asdict

from ...domain.errors import NotFound, ValidationError
from ...domain.vault import Login, check_master, generate_password, strength
from ..ports import Clock, VaultCrypto, VaultFile
from ..records import LoginRecord

MAGIC = b"QVLT1"  # file = MAGIC + salt (16) + sealed JSON
SALT = 16
IDLE_LOCK_SECONDS = 5 * 60


class VaultService:
    """The password vault: an encrypted file on this device (never in the database, so never synced).
    Unlocked = the key and the logins live in memory until `lock()` or 5 idle minutes."""

    def __init__(self, file: VaultFile, crypto: VaultCrypto, clock: Clock):
        self._file, self._crypto, self._clock = file, crypto, clock
        self._key: bytes | None = None
        self._salt = b""
        self._logins: list[Login] = []
        self._touched = 0.0

    # ---- locking ----

    def exists(self) -> bool:
        return self._file.read() is not None

    @property
    def unlocked(self) -> bool:
        return self._key is not None

    def create(self, master: str, again: str) -> None:
        if self.exists():
            raise ValidationError("There is already a vault on this device.")
        if master != again:
            raise ValidationError("The two passwords are different.")
        check_master(master)
        self._salt = self._crypto.new_salt(SALT)
        self._key = self._crypto.derive(master, self._salt)
        self._logins = []
        self._save()
        self.touch()

    def unlock(self, master: str) -> None:
        blob = self._file.read()
        if blob is None:
            raise NotFound("No vault yet.")
        if not blob.startswith(MAGIC):
            raise ValidationError("The vault file is damaged.")
        salt, sealed = blob[len(MAGIC):len(MAGIC) + SALT], blob[len(MAGIC) + SALT:]
        key = self._crypto.derive(master, salt)
        try:
            data = json.loads(self._crypto.open(key, sealed).decode("utf-8"))
        except ValueError:
            raise ValidationError("Wrong master password.") from None
        self._key, self._salt = key, salt
        self._logins = [Login(**row) for row in data.get("logins", [])]
        self.touch()

    def lock(self) -> None:
        self._key = None
        self._logins = []

    def touch(self) -> None:
        self._touched = self._clock.now().timestamp()

    def lock_if_idle(self) -> bool:
        """True if it was open and has now locked itself (nothing done for 5 minutes)."""
        if self.unlocked and self._clock.now().timestamp() - self._touched >= IDLE_LOCK_SECONDS:
            self.lock()
            return True
        return False

    def change_master(self, old: str, new: str, again: str) -> None:
        self._need_open()
        if new != again:
            raise ValidationError("The two passwords are different.")
        check_master(new)
        current = self._key
        if self._crypto.derive(old, self._salt) != current:
            raise ValidationError("Wrong master password.")
        self._salt = self._crypto.new_salt(SALT)
        self._key = self._crypto.derive(new, self._salt)
        self._save()

    # ---- helpers for the screen ----

    @staticmethod
    def generate_password(length: int = 20) -> str:
        return generate_password(length)

    @staticmethod
    def strength(password: str) -> int:
        """0 (very weak) to 4 (strong)."""
        return strength(password)

    # ---- logins ----

    def logins(self, query: str = "") -> list[LoginRecord]:
        self._need_open()
        self.touch()
        return [_record(x) for x in sorted((x for x in self._logins if x.matches(query)), key=lambda x: x.title.lower())]

    def login(self, login_id: str) -> LoginRecord:
        self._need_open()
        for x in self._logins:
            if x.id == login_id:
                return _record(x)
        raise NotFound("That login is gone.")

    def save(self, login_id: str | None, title: str, username: str = "", password: str = "", url: str = "",
             notes: str = "") -> LoginRecord:
        self._need_open()
        new = Login(login_id or secrets.token_hex(8), title.strip(), username.strip(), password, url.strip(), notes,
                    self._clock.now().isoformat(timespec="seconds"))
        new.validate()
        self._logins = [x for x in self._logins if x.id != new.id] + [new]
        self._save()
        self.touch()
        return _record(new)

    def delete(self, login_id: str) -> None:
        self._need_open()
        self._logins = [x for x in self._logins if x.id != login_id]
        self._save()
        self.touch()

    def restore(self, login: LoginRecord) -> None:
        """Undo a delete."""
        self._need_open()
        self._logins = [x for x in self._logins if x.id != login.id] + [Login(**asdict(login))]
        self._save()

    # ---- inside ----

    def _need_open(self):
        if self._key is None:
            raise ValidationError("The vault is locked.")

    def _save(self):
        plain = json.dumps({"logins": [asdict(x) for x in self._logins]}).encode("utf-8")
        self._file.write(MAGIC + self._salt + self._crypto.seal(self._key, plain))


def _record(x: Login) -> LoginRecord:
    return LoginRecord(x.id, x.title, x.username, x.password, x.url, x.notes, x.updated)
