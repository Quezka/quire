import pytest

from quire.application.services.vault import VaultService
from quire.domain.errors import ValidationError
from quire.domain.vault import generate_password, strength
from quire.infrastructure.vault import MemoryVaultFile, ScryptAesGcm, VaultFileOnDisk


def make(clock, file=None):
    return VaultService(file or MemoryVaultFile(), ScryptAesGcm(n=2 ** 10), clock)


def test_create_unlock_lock_and_wrong_password(clock):
    file = MemoryVaultFile()
    v = make(clock, file)
    assert not v.exists()
    with pytest.raises(ValidationError):
        v.create("short", "short")
    with pytest.raises(ValidationError):
        v.create("long enough 1", "long enough 2")
    v.create("correct horse", "correct horse")
    v.save(None, "Bank", "me@x.org", "s3cret!", "https://bank.example")
    assert b"s3cret" not in file.data and b"Bank" not in file.data  # encrypted at rest
    v.lock()
    with pytest.raises(ValidationError):
        v.logins()
    again = make(clock, file)
    with pytest.raises(ValidationError, match="Wrong"):
        again.unlock("wrong horse")
    again.unlock("correct horse")
    [login] = again.logins("bank")
    assert login.password == "s3cret!" and login.username == "me@x.org"


def test_change_master_and_idle_lock(clock):
    v = make(clock)
    v.create("first password", "first password")
    item = v.save(None, "Mail", password="p")
    v.change_master("first password", "second password", "second password")
    v.lock()
    v.unlock("second password")
    assert v.login(item.id).password == "p"
    from datetime import timedelta
    start = clock.now()
    v._clock = type("Later", (), {"now": lambda self: start + timedelta(minutes=4)})()
    assert not v.lock_if_idle()
    v._clock = type("Later", (), {"now": lambda self: start + timedelta(minutes=6)})()
    assert v.lock_if_idle() and not v.unlocked


def test_file_is_private_and_whole(tmp_path, clock):
    import os
    import sys
    path = tmp_path / "quire.vault"
    v = make(clock, VaultFileOnDisk(path))
    v.create("a master pw", "a master pw")
    assert path.exists() and not path.with_suffix(".partial").exists()
    if sys.platform != "win32":
        assert oct(os.stat(path).st_mode & 0o777) == "0o600"


def test_generator_and_strength():
    pw = generate_password(24)
    assert len(pw) == 24 and strength(pw) == 4
    assert strength("abc") <= 1 and strength("") == 0
    assert all(c.isalnum() for c in generate_password(16, symbols=False))
