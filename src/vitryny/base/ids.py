"""Номери сервера: `ВИД-` і 12 випадкових цифр, перша не 0 (Docs/conventions.md, «Номери»).

Token, код, разова адреса — `secret()`: 32 випадкові байти base64url (43 знаки); у базі — `digest()`, sha256.
"""

import base64
import hashlib
import re
import secrets

# вітрина, картка, запит, програма agent, формула, група «інше», текст людини (не для agent)
KINDS = ("a", "c", "r", "k", "f", "g", "h")

_DIGITS = 12
SECRET_BYTES = 32
_LOWEST = 10 ** (_DIGITS - 1)
_FORMAT = {kind: re.compile(rf"{kind}-[1-9][0-9]{{{_DIGITS - 1}}}") for kind in KINDS}


def new(kind: str) -> str:
    """Новий номер виду `kind` із `secrets`; невідомий вид — ValueError."""
    if kind not in _FORMAT:
        raise ValueError("ids.new: невідомий вид номера")
    return f"{kind}-{_LOWEST + secrets.randbelow(9 * _LOWEST)}"


def parse(kind: str, s: object) -> str:
    """Той самий рядок, якщо він точно номер виду `kind`; інакше ValueError, у тексті якого значення немає."""
    pattern = _FORMAT.get(kind) if isinstance(kind, str) else None
    if pattern is None:
        raise ValueError("ids.parse: невідомий вид номера")
    if not isinstance(s, str) or pattern.fullmatch(s) is None:
        raise ValueError(f"ids.parse: не номер виду {kind}")
    return s


def secret() -> str:
    """32 випадкові байти з `secrets`, base64url без `=`: 43 знаки `[A-Za-z0-9_-]`."""
    return base64.urlsafe_b64encode(secrets.token_bytes(SECRET_BYTES)).rstrip(b"=").decode("ascii")


def digest(s: str) -> str:
    """sha256 hex рядка (UTF-8): так token і код лежать у базі."""
    return hashlib.sha256(s.encode("utf-8")).hexdigest()
