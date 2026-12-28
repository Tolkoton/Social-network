"""Читання журналу `event` для дій: скільки подій має вітрина (картка 25, ліміти).

Пише журнал лише `log/append.py`; тут — лише SELECT у транзакції чи з'єднанні того, хто питає.
"""

from datetime import datetime

import psycopg

from vitryny.log.types import EventType
from vitryny.out.values import Id

Connection = psycopg.Connection[tuple[object, ...]]
SHOWCASE_KIND = "a"


class QueryRefused(ValueError):
    """Аргумент не того типу: тип не EventType, вітрина не a-…, час без поясу. Текст без значень."""


def count(tx: Connection, type: EventType, showcase: Id, since: datetime) -> int:
    """Скільки подій типу `type` має вітрина `showcase` з `at` не раніше за `since`."""
    if not isinstance(type, EventType):
        raise QueryRefused("count: type не EventType")
    if not isinstance(showcase, Id) or showcase.kind != SHOWCASE_KIND:
        raise QueryRefused("count: showcase не номер вітрини")
    if not isinstance(since, datetime) or since.tzinfo is None:
        raise QueryRefused("count: since не час із поясом")
    row = tx.execute(
        "SELECT count(*) FROM event WHERE type = %s AND showcase = %s AND at >= %s",
        (type.value, showcase.value, since),
    ).fetchone()
    found = row[0] if row is not None else None
    if not isinstance(found, int):
        raise QueryRefused("count: база повернула не ціле")
    return found
