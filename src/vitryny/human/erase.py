"""Стерти слова людини: об'єкт з оригіналів, стан `erased`, подія `text.erased` (refs h-).

`erase_objects(h)` (картка 56) — лише об'єкти цього `h-` в обох бакетах (карантин і оригінали), без стану й події;
повторюване: об'єкта вже немає — так само добре. Його кличе видалення вітрини (`auth/delete.py`) до транзакції, а
тоді `erase(tx, h, objects=False)` — стан і подія без повторного виклику Google.
"""

import psycopg

from vitryny.base import ids
from vitryny.human import storage
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

ERASED = "erased"


def erase_objects(h: str, conn: Connection | None = None) -> None:
    """Стерти об'єкт рядка `h-…` з карантину й з оригіналів; рядка немає — нічого. Нічого не пише в базу. `conn` —
    з'єднання, з якого прочитати назву об'єкта (немає — своє).

    Не номер h- — ValueError без значення; збій Cloud Storage — `storage.StorageFailed`.
    """
    ids.parse("h", h)
    if conn is None:
        with db.connect() as own:
            row = own.execute("SELECT object FROM human_text WHERE id = %s", (h,)).fetchone()
    else:
        row = conn.execute("SELECT object FROM human_text WHERE id = %s", (h,)).fetchone()
    if row is None or not isinstance(row[0], str):
        return
    where = storage.buckets()
    for bucket in (where.quarantine, where.originals):
        storage.delete(bucket, row[0])


def erase(tx: Connection, h: str, objects: bool = True) -> Id | Refusal:
    """Стирає текст `h-…` у транзакції `tx`; повертає його номер.

    Немає — `Refusal(absence)`, уже `rejected` чи `erased` — `Refusal(state)`, збій Cloud Storage — `Refusal(fault)`;
    у всіх трьох нічого не змінено. Рядок береться `FOR UPDATE` до виклику Google, а `append` (lock журналу) —
    після нього. `objects=False` — об'єкти вже стерто (`erase_objects`): лише стан і подія, без Google.
    """
    try:
        number = Id("h", ids.parse("h", h))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, None)
    row = tx.execute("SELECT showcase, object, state FROM human_text WHERE id = %s FOR UPDATE", (h,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, None)
    showcase, name, state = row
    if state != "accepted" or not isinstance(name, str):
        return Refusal(ErrorCode.STATE, None)
    if objects:
        try:
            storage.delete(storage.buckets().originals, name)
        except storage.StorageFailed:
            return Refusal(ErrorCode.FAULT, None)
    tx.execute("UPDATE human_text SET state = %s WHERE id = %s", (ERASED, h))
    append(
        tx,
        EventType.TEXT_ERASED,
        showcase=Id("a", showcase) if isinstance(showcase, str) else None,
        refs=(number,),
    )
    return number
