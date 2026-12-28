"""Словник кодів і їхніх назв (Docs/architecture.md, «Словник»): єдине джерело `Code` і `Label` для кодів.

Таблиця `code` (міграція 0006): код, наша назва, група, фраза для речення, версія. Пише її лише `vn vocab load`
(`ops/vocab.py`) з файлів `vocab/data/*.toml`; тут — лише читання. Версія словника — найбільша `version`,
для порожньої таблиці — 0. Назви тем видає `workshop/topics.py`.
"""

from pathlib import Path

import psycopg

from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Label

Connection = psycopg.Connection[tuple[object, ...]]

DATA = Path(__file__).resolve().parent / "data"
VERSION_HI = 2**31 - 1  # version — int у базі
# Переліки tool `vocab`, яких у таблиці немає: строки картки (`settings/start.py`) і самі групи словника.
# Групи з такою назвою в словнику бути не може — `vn vocab load` її не прийме.
OWN_LISTS = frozenset({"terms", "groups"})


class Refused(Exception):
    """Рядок не код словника: `refusal` — `Refusal("code", field)`; значення, що прийшло, не повторює."""

    def __init__(self, refusal: Refusal) -> None:
        super().__init__("vocab: не код словника")
        self.refusal = refusal


class Broken(Exception):
    """Рядок таблиці `code` не того виду: у базу писали повз `vn vocab load`. Текст без значень."""


def code(tx: Connection, s: object, field: str, grp: str | None = None) -> Code:
    """`Code` для рядка `s`, якщо такий код є в словнику (і, коли `grp` дано, у цій групі); інакше — Refused з
    `Refusal("code", field)`."""
    refused = Refused(Refusal(ErrorCode.CODE, field))
    if not isinstance(s, str):
        raise refused
    try:
        candidate = Code(s)
    except ValueError:
        raise refused from None
    row = tx.execute("SELECT grp FROM code WHERE code = %s", (candidate.value,)).fetchone()
    if row is None or (grp is not None and row[0] != grp):
        raise refused
    return candidate


def _label(value: object) -> Label:
    if not isinstance(value, str):
        raise Broken("vocab: назва в таблиці code не рядок")
    try:
        return Label(value)
    except ValueError:
        raise Broken("vocab: назва в таблиці code не Label") from None


def label(tx: Connection, code: Code) -> Label:
    """Наша назва коду; коду немає — KeyError без значення (Code уже з `vocab.code`)."""
    row = tx.execute("SELECT label FROM code WHERE code = %s", (code.value,)).fetchone()
    if row is None:
        raise KeyError("vocab: коду немає")
    return _label(row[0])


def phrase(tx: Connection, code: Code) -> Label | None:
    """Фраза коду для речення ідеї; без фрази — None; коду немає — KeyError без значення."""
    row = tx.execute("SELECT phrase FROM code WHERE code = %s", (code.value,)).fetchone()
    if row is None:
        raise KeyError("vocab: коду немає")
    return None if row[0] is None else _label(row[0])


def group(tx: Connection, grp: str) -> list[tuple[Code, Label]]:
    """Коди групи з назвами за кодом; невідома група — порожньо."""
    rows = tx.execute("SELECT code, label FROM code WHERE grp = %s ORDER BY code", (grp,)).fetchall()
    found: list[tuple[Code, Label]] = []
    for value, name in rows:
        if not isinstance(value, str):
            raise Broken("vocab: код у таблиці code не рядок")
        try:
            found.append((Code(value), _label(name)))
        except ValueError:
            raise Broken("vocab: код у таблиці code не Code") from None
    return found


def groups(tx: Connection) -> list[tuple[Code, int]]:
    """Групи словника за назвою і скільки в кожній кодів."""
    rows = tx.execute("SELECT grp, count(*) FROM code GROUP BY grp ORDER BY grp").fetchall()
    found: list[tuple[Code, int]] = []
    for name, count in rows:
        if not isinstance(name, str) or not isinstance(count, int) or isinstance(count, bool):
            raise Broken("vocab: група в таблиці code не рядок")
        try:
            found.append((Code(name), count))
        except ValueError:
            raise Broken("vocab: група в таблиці code не Code") from None
    return found


def version(tx: Connection) -> int:
    """Версія словника: найбільша `version`; порожня таблиця — 0."""
    row = tx.execute("SELECT coalesce(max(version), 0) FROM code").fetchone()
    value = row[0] if row is not None else 0
    if not isinstance(value, int) or isinstance(value, bool):
        raise Broken("vocab: version не ціле")
    return value
