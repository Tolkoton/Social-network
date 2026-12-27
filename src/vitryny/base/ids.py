"""Номери сервера: `ВИД-` і 12 випадкових цифр, перша не 0 (Docs/conventions.md, «Номери»)."""

import re
import secrets

# вітрина, картка, запит, програма agent, формула, група «інше», текст людини (не для agent)
KINDS = ("a", "c", "r", "k", "f", "g", "h")

_DIGITS = 12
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
