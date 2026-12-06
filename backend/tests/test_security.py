"""Tests for password hashing and the secret store."""

from __future__ import annotations

from pathlib import Path

from shuukatsu.security import PasswordStore, hash_password, verify_password


def test_hash_and_verify_roundtrip() -> None:
    stored = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", stored) is True


def test_verify_rejects_wrong_password() -> None:
    stored = hash_password("correct horse battery staple")
    assert verify_password("wrong", stored) is False


def test_hash_uses_random_salt() -> None:
    first = hash_password("same password")
    second = hash_password("same password")
    assert first != second
    assert verify_password("same password", first) is True
    assert verify_password("same password", second) is True


def test_store_set_and_verify(tmp_path: Path) -> None:
    store = PasswordStore(tmp_path)
    assert store.has_password is False
    store.set_password("hunter2-is-too-short")
    assert store.has_password is True
    assert store.verify("hunter2-is-too-short") is True
    assert store.verify("nope") is False


def test_store_persists_across_instances(tmp_path: Path) -> None:
    PasswordStore(tmp_path).set_password("a long enough password")
    reloaded = PasswordStore(tmp_path)
    assert reloaded.has_password is True
    assert reloaded.verify("a long enough password") is True


def test_store_writes_no_temp_file(tmp_path: Path) -> None:
    PasswordStore(tmp_path).set_password("a long enough password")
    files = [path.name for path in tmp_path.iterdir()]
    assert files == ["secrets.json"]
