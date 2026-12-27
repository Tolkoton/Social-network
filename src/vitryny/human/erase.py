"""Стерти слова людини: об'єкт з оригіналів, стан `erased`, подія `text.erased` (refs h-)."""

import psycopg

from vitryny.base import ids
from vitryny.human import storage
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id

Connection = psycopg.Connection[tuple[object, ...]]

ERASED = "erased"


def erase(tx: Connection, h: str) -> Id | Refusal:
    """Стирає текст `h-…` у транзакції `tx`; повертає його номер.

    Немає — `Refusal(absence)`, уже `rejected` чи `erased` — `Refusal(state)`, збій Cloud Storage — `Refusal(fault)`;
    у всіх трьох нічого не змінено. Рядок береться `FOR UPDATE` до виклику Google, а `append` (lock журналу) —
    після нього.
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
