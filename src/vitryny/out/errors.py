"""Помилка — лише код і назва нашого поля: `{"error": {"code": ІМЕННИК, "field": НАШЕ_ПОЛЕ|null}}`.

Коди — Docs/conventions.md, «Вхід і помилка». Введеного помилка не повторює.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

_FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")


class ErrorCode(StrEnum):
    FIELD = "field"
    TYPE = "type"
    RANGE = "range"
    LENGTH = "length"
    CODE = "code"
    ABSENCE = "absence"
    OWNERSHIP = "ownership"
    STATE = "state"
    LIMIT = "limit"
    REPETITION = "repetition"
    CLOSURE = "closure"
    TOKEN = "token"
    REJECTION = "rejection"
    FORMAT = "format"
    SIZE = "size"
    FAULT = "fault"


@dataclass(frozen=True)
class FieldName:
    """Назва нашого поля з коду (схема tool, форма сторінки) — ніколи не те, що прийшло."""

    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or _FIELD_NAME.fullmatch(self.name) is None:
            raise ValueError("FieldName: не назва поля [a-z][a-z0-9_]")


@dataclass(frozen=True)
class Refusal:
    """Відмова: код і, якщо є, назва нашого поля з коду."""

    code: ErrorCode
    field: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.code, ErrorCode):
            raise TypeError("Refusal: code не ErrorCode")
        if self.field is not None:
            FieldName(self.field)


def refusal_record(r: Refusal) -> Mapping[str, Mapping[str, ErrorCode | FieldName | None]]:
    """Запис виходу для `encode`: `{"error": {"code": …, "field": …}}`."""
    return {"error": {"code": r.code, "field": None if r.field is None else FieldName(r.field)}}
