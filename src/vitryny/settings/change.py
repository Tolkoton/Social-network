"""Нова версія значення важеля (картка 23): `set_value`, `revert` і спільний запис версії для засіву.

Кожна версія — рядок `setting` і подія `setting.changed` у тій самій транзакції `tx`: codes — код важеля, хто
(`by.seed`, `by.operator`) і, для вибору, код вибору; nums — `version`, `value` (для числа), `idea` (коли є).
Рядок `lever` береться під FOR UPDATE: дві зміни одного важеля не дістануть одну версію.
"""

from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Num
from vitryny.settings import VERSION_HI, Connection, Current, Refused, current
from vitryny.settings.start import CHOICE, LEVER_ORDER, NUMBER

SEED = "seed"
OPERATOR = "operator"
BY = (SEED, OPERATOR)
IDEA_HI = 2**31 - 1  # idea — int у базі
VALUE = "value"


def write(tx: Connection, lever: Current, value: int | str, by: str, version: int, idea: int | None = None) -> int:
    """Рядок `setting` версії `version` важеля `lever` і подія `setting.changed`; повертає версію.

    Значення вже перевірене: число — у `lo..hi`, вибір — з `choices`.
    """
    code, kind, lo, hi = lever.code, lever.kind, lever.lo, lever.hi
    if by not in BY:
        raise ValueError("settings: by не seed і не operator")
    codes = [Code(code), Code(f"by.{by}")]
    nums: dict[str, Num] = {"version": Num(version, 1, VERSION_HI)}
    if kind == NUMBER:
        assert isinstance(value, int) and lo is not None and hi is not None
        nums[VALUE] = Num(value, lo, hi)
    else:
        assert isinstance(value, str)
        codes.append(Code(value))
    if idea is not None:
        nums["idea"] = Num(idea, 1, IDEA_HI)
    at = datetime.now(UTC)
    tx.execute(
        "INSERT INTO setting (lever, version, value, by, idea, at) VALUES (%s, %s, %s, %s, %s, %s)",
        (code, version, Jsonb(value), by, idea, at),
    )
    append(tx, EventType.SETTING_CHANGED, codes=codes, nums=nums)
    return version


def _range() -> Refused:
    return Refused(Refusal(ErrorCode.RANGE, VALUE))


def _check(tx: Connection, lever: Current, value: object) -> int | str:
    """Значення для важеля: число в `lo..hi` і в межах між важелями — інакше `range`; не ціле — `type`;
    вибір не з `choices` — `code`. Поле — `value`."""
    if lever.kind == CHOICE:
        if not isinstance(value, str) or value not in lever.choices:
            raise Refused(Refusal(ErrorCode.CODE, VALUE))
        return value
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refused(Refusal(ErrorCode.TYPE, VALUE))
    if lever.lo is None or lever.hi is None or not lever.lo <= value <= lever.hi:
        raise _range()
    for small, big in LEVER_ORDER:
        if lever.code == small and value > _number(tx, big):
            raise _range()
        if lever.code == big and value < _number(tx, small):
            raise _range()
    return value


def _number(tx: Connection, code: str) -> int:
    found = current(tx, code)
    if not isinstance(found.value, int):
        raise Refused(Refusal(ErrorCode.CODE, "code"))
    return found.value


def set_value(tx: Connection, code: str, value: object, by: str, idea: int | None = None) -> int:
    """Нова версія важеля `code` зі значенням `value`; повертає її номер. Відмова — Refused, нічого не записано."""
    lever = current(tx, code, lock=True)
    checked = _check(tx, lever, value)
    return write(tx, lever, checked, by, lever.version + 1, idea)


def revert(tx: Connection, code: str, by: str = OPERATOR) -> tuple[int, int | str]:
    """Нова версія зі значенням передостанньої; повертає (версія, значення). Є лише версія 1 — `state`."""
    lever = current(tx, code, lock=True)
    if lever.version < 2:
        raise Refused(Refusal(ErrorCode.STATE, "code"))
    row = tx.execute(
        "SELECT value FROM setting WHERE lever = %s AND version = %s", (lever.code, lever.version - 1)
    ).fetchone()
    if row is None:
        raise Refused(Refusal(ErrorCode.STATE, "code"))
    checked = _check(tx, lever, row[0])
    return write(tx, lever, checked, by, lever.version + 1), checked
