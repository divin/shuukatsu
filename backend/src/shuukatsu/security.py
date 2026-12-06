"""Password hashing, the secret store, and session tokens."""

from __future__ import annotations

import hashlib
import json
import secrets
from pathlib import Path

from .config import atomic_write_json

#: scrypt parameters: 2^14 iterations, block size 8, parallelism 1.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a random salt.

    Returns
    -------
    str
        A ``scrypt$<salt_hex>$<hash_hex>`` string suitable for storage.
    """
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored ``scrypt$...`` hash.

    Returns
    -------
    bool
        True when the password matches; False on mismatch or a malformed hash.
    """
    try:
        _, salt_hex, hash_hex = stored.split("$")
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
        )
        return secrets.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


class PasswordStore:
    """Stores the UI password hash in secrets.json in the data directory."""

    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "secrets.json"

    @property
    def has_password(self) -> bool:
        """True once a password has been set."""
        return self._load().get("password_hash") is not None

    def set_password(self, password: str) -> None:
        """Hash and store the given password, atomically."""
        self._write({"password_hash": hash_password(password)})

    def verify(self, password: str) -> bool:
        """Check a password against the stored hash."""
        stored = self._load().get("password_hash")
        if stored is None:
            return False
        return verify_password(password, stored)

    def _load(self) -> dict[str, str]:
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def _write(self, payload: dict[str, str]) -> None:
        atomic_write_json(self._path, json.dumps(payload, indent=2))


class SessionManager:
    """In-memory session tokens.

    Sessions are lost on restart; for a single-user self-hosted tool that
    just means logging in again, which is cheap.
    """

    def __init__(self) -> None:
        self._tokens: set[str] = set()

    def create(self) -> str:
        """Create and register a new session token."""
        token = secrets.token_urlsafe(32)
        self._tokens.add(token)
        return token

    def is_valid(self, token: str | None) -> bool:
        """True when the token belongs to a live session."""
        return token is not None and token in self._tokens

    def revoke(self, token: str) -> None:
        """End a session (no-op when the token is unknown)."""
        self._tokens.discard(token)
