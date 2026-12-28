"""Налаштування: теми, важелі та їхні версії (картка 23; Docs/conventions.md, «Налаштування»).

Таблиці `topic`, `lever`, `setting` (міграція 0010). Теми й важелі пише лише засів (`settings/seed.py`) зі
`settings/start.py`; нову версію значення — лише `settings/change.py`. Чинне значення — найбільша `version`.
Тут — читання: `value` (важіль-число), `choice` (важіль-вибір), `topics` і `levers` для виводу. Назви тем і важелів
видає лише `settings`, як назви кодів — `vocab`.
"""

from dataclasses import dataclass

import psycopg

from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Label, Num
from vitryny.settings.start import CHOICE, NUMBER

Connection = psycopg.Connection[tuple[object, ...]]

VERSION_HI = 2**31 - 1  # version — int у базі
FIELD = "code"


class Refused(Exception):
    """Відмова налаштувань: `refusal` — код і наше поле; значення, що прийшло, не повторює."""

    def __init__(self, refusal: Refusal) -> None:
        super().__init__(f"settings: відмова {refusal.code.value} {refusal.field or '—'}")
        self.refusal = refusal


class Broken(Exception):
    """Рядок `lever` чи `setting` не того виду: у базу писали повз `settings`. Текст без значень."""


@dataclass(frozen=True)
class Current:
    """Важіль із чинним значенням: те, що лежить у `lever`, і найбільша версія з `setting`."""

    code: str
    topic: str | None
    label: str
    kind: str
    lo: int | None
    hi: int | None
    choices: tuple[str, ...]
    value: int | str
    version: int


@dataclass(frozen=True)
class Shown:
    """Важіль для виводу: код, тема (None — «не міняється в Майстерні»), назва, значення (`Num` з межами для числа,
    `Code` для вибору), вибори, версія."""

    code: Code
    topic: Code | None
    label: Label
    value: Num | Code
    choices: tuple[Code, ...]
    version: Num


_CURRENT = (
    "SELECT l.code, l.topic, l.label, l.kind, l.lo, l.hi, l.choices, s.value, s.version FROM lever l"
    " JOIN LATERAL (SELECT value, version FROM setting WHERE lever = l.code ORDER BY version DESC LIMIT 1) s ON true"
)


def _current(row: tuple[object, ...]) -> Current:
    code, topic, label, kind, lo, hi, choices, value, version = row
    if not isinstance(code, str) or not isinstance(label, str) or not isinstance(version, int):
        raise Broken("settings: рядок lever чи setting не того виду")
    if topic is not None and not isinstance(topic, str):
        raise Broken("settings: тема не рядок")
    listed = tuple(str(item) for item in choices) if isinstance(choices, list) else ()
    if kind == NUMBER:
        if not all(isinstance(part, int) and not isinstance(part, bool) for part in (lo, hi, value)):
            raise Broken("settings: важіль-число без меж чи не ціле")
    elif kind == CHOICE:
        if not isinstance(value, str) or value not in listed:
            raise Broken("settings: вибір не з choices")
    else:
        raise Broken("settings: невідомий вид важеля")
    assert isinstance(value, int | str)
    return Current(
        code,
        topic,
        label,
        kind,
        lo if isinstance(lo, int) else None,
        hi if isinstance(hi, int) else None,
        listed,
        value,
        version,
    )


def current(tx: Connection, code: object, lock: bool = False) -> Current:
    """Важіль `code` з чинним значенням; невідомий код — Refused `code`. `lock` — рядок `lever` під FOR UPDATE."""
    if not isinstance(code, str):
        raise Refused(Refusal(ErrorCode.CODE, FIELD))
    if lock:
        tx.execute("SELECT code FROM lever WHERE code = %s FOR UPDATE", (code,))
    row = tx.execute(_CURRENT + " WHERE l.code = %s", (code,)).fetchone()
    if row is None:
        raise Refused(Refusal(ErrorCode.CODE, FIELD))
    return _current(row)


def value(tx: Connection, code: str) -> int:
    """Чинне значення важеля-числа; невідомий код чи важіль-вибір — Refused `code`."""
    found = current(tx, code)
    if found.kind != NUMBER or not isinstance(found.value, int):
        raise Refused(Refusal(ErrorCode.CODE, FIELD))
    return found.value


def choice(tx: Connection, code: str) -> str:
    """Чинний вибір важеля-вибору (код `x.…`); невідомий код чи важіль-число — Refused `code`."""
    found = current(tx, code)
    if found.kind != CHOICE or not isinstance(found.value, str):
        raise Refused(Refusal(ErrorCode.CODE, FIELD))
    return found.value


def _label(text: str) -> Label:
    try:
        return Label(text)
    except ValueError:
        raise Broken("settings: назва не Label") from None


def topics(tx: Connection) -> list[tuple[Code, Label]]:
    """Теми за кодом: код і наша назва."""
    rows = tx.execute("SELECT code, label FROM topic ORDER BY code").fetchall()
    return [(Code(str(code)), _label(str(label))) for code, label in rows]


def shown(found: Current) -> Shown:
    """`Current` у типах `out`."""
    value: Num | Code
    if found.kind == NUMBER and isinstance(found.value, int) and found.lo is not None and found.hi is not None:
        value = Num(found.value, found.lo, found.hi)
    else:
        value = Code(str(found.value))
    return Shown(
        Code(found.code),
        None if found.topic is None else Code(found.topic),
        _label(found.label),
        value,
        tuple(Code(item) for item in found.choices),
        Num(found.version, 1, VERSION_HI),
    )


def levers(tx: Connection) -> list[Shown]:
    """Усі важелі з чинним значенням, за темою (без теми — наприкінці), тоді за кодом."""
    rows = tx.execute(_CURRENT + " ORDER BY l.topic NULLS LAST, l.code").fetchall()
    return [shown(_current(row)) for row in rows]
