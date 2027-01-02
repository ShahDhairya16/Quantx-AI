"""Password hashing, sign-in throttling and production checks."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time

SCRYPT = {"n": 2**15, "r": 8, "p": 1}
SCRYPT_MEMORY = 64 * 1024 * 1024
MIN_PASSWORD_LENGTH = 10


def is_production() -> bool:
    return os.getenv("QUANTX_ENV", "").strip().lower() == "production"


def check_production_settings() -> None:
    """Refuse to start a production server with unsafe settings."""
    if not is_production():
        return
    problems = []
    if len(os.getenv("QUANTX_AUTH_SECRET", "")) < 32:
        problems.append("QUANTX_AUTH_SECRET must be a random value of at least 32 characters")
    if os.getenv("MYSQL_USER", "root") == "root" or not os.getenv("MYSQL_PASSWORD", ""):
        problems.append("MySQL needs its own user with a password, not root")
    if "*" in os.getenv("QUANTX_ALLOWED_ORIGINS", ""):
        problems.append("QUANTX_ALLOWED_ORIGINS must name the allowed sites, not *")
    if problems:
        raise RuntimeError("Not safe for production: " + "; ".join(problems) + ". Edit backend/.env.")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MEMORY, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


_UNKNOWN_USER_HASH = hash_password(secrets.token_hex(16))


def needs_upgrade(encoded: object) -> bool:
    return not (isinstance(encoded, str) and encoded.startswith("scrypt$"))


def verify_password(password: str, encoded: object) -> bool:
    """Check scrypt hashes, and the old demo MD5 format until its next login replaces it."""
    if not isinstance(encoded, str) or not encoded:
        verify_password(password, _UNKNOWN_USER_HASH)
        return False
    try:
        if encoded.startswith("scrypt$"):
            _, n, r, p, salt, digest = encoded.split("$")
            return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)), bytes.fromhex(digest))
        if len(encoded) == 32:
            return hmac.compare_digest(hashlib.md5(password.encode("utf-8")).digest(), bytes.fromhex(encoded))
    except ValueError:
        pass
    return False


class LoginThrottle:
    """Counts failed sign-ins in memory: per email and address, and per address overall."""

    WINDOW = 15 * 60
    PER_ACCOUNT = 5
    PER_ADDRESS = 30

    def __init__(self) -> None:
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: tuple[str, str], now: float) -> list[float]:
        recent = [moment for moment in self._failures.get(key, []) if now - moment < self.WINDOW]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def seconds_to_wait(self, email: str, address: str) -> int:
        now = time.monotonic()
        with self._lock:
            wait = 0.0
            for key, limit in (((email, address), self.PER_ACCOUNT), (("", address), self.PER_ADDRESS)):
                recent = self._recent(key, now)
                if len(recent) >= limit:
                    wait = max(wait, self.WINDOW - (now - recent[-limit]))
            return int(wait) + 1 if wait else 0

    def failed(self, email: str, address: str) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._failures) > 10_000:  # forget expired entries so memory stays bounded
                for key in list(self._failures):
                    self._recent(key, now)
            for key in ((email, address), ("", address)):
                self._failures.setdefault(key, []).append(now)

    def succeeded(self, email: str, address: str) -> None:
        with self._lock:
            self._failures.pop((email, address), None)
