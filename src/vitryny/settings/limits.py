"""Денні ліміти вітрини: пошуки, запити на знайомство, ідеї (картка 25; Docs/architecture.md, «Ліміти й гроші»).

Межа — чинне значення важеля (`settings.value`): новачок (`is_new`) і старша вітрина мають свої для пошуків і
запитів, ідеї — одна межа для всіх. Витрачене — події виду з журналу від початку доби UTC (`log/query.py: count`).
`spend` дія кличе в своїй транзакції зміни перед дією; подію, яку рахує ліміт, пише сама дія в тій самій транзакції
(`idea_add` — картка 28, `search` — 42, `request` — 51). Ліміт скриньки (`v.inbox_newcomers`) — картка 51.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from vitryny import settings
from vitryny.log.query import count
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id

Connection = psycopg.Connection[tuple[object, ...]]


@dataclass(frozen=True)
class Kind:
    """Вид ліміту: подія, яку він рахує, і важелі межі для новачка й для старшої вітрини."""

    event: EventType
    new: str
    old: str


# Ключ — назва ліміту в `me.limits` і поле відмови `limit`.
KINDS: dict[str, Kind] = {
    "searches": Kind(EventType.SEARCH_MADE, "v.searches_new", "v.searches_old"),
    "requests": Kind(EventType.REQUEST_SENT, "v.requests_new", "v.requests_old"),
    "ideas": Kind(EventType.IDEA_ADDED, "v.ideas_day", "v.ideas_day"),
}
NEWCOMER = "v.newcomer_days"


class Broken(Exception):
    """Вітрини немає чи її рядок не того виду. Текст без значень."""


def _created_at(tx: Connection, showcase: Id, lock: bool = False) -> datetime:
    query = "SELECT created_at FROM showcase WHERE id = %s" + (" FOR UPDATE" if lock else "")
    row = tx.execute(query, (showcase.value,)).fetchone()
    created = row[0] if row is not None else None
    if not isinstance(created, datetime):
        raise Broken("limits: вітрини немає")
    return created


def is_new(tx: Connection, showcase: Id) -> bool:
    """Новачок: `showcase.created_at` пізніше за зараз мінус `v.newcomer_days` днів."""
    days = settings.value(tx, NEWCOMER)
    return _created_at(tx, showcase) > datetime.now(UTC) - timedelta(days=days)


def limit(tx: Connection, showcase: Id, kind: str) -> int:
    """Чинна денна межа виду `kind` для цієї вітрини; невідомий вид — KeyError."""
    found = KINDS[kind]
    return settings.value(tx, found.new if is_new(tx, showcase) else found.old)


def hi(tx: Connection, kind: str) -> int:
    """Найбільше `hi` важелів виду `kind`: верхня межа `Num` залишку в `me`."""
    found = KINDS[kind]
    bounds = [settings.current(tx, code).hi for code in (found.new, found.old)]
    return max(bound for bound in bounds if bound is not None)


def remaining(tx: Connection, showcase: Id, kind: str) -> int:
    """Межа мінус події виду `kind` цієї вітрини від початку доби UTC, не менше 0."""
    day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(limit(tx, showcase, kind) - count(tx, KINDS[kind].event, showcase, day), 0)


def spend(tx: Connection, showcase: Id, kind: str) -> None:
    """У транзакції зміни дії: рядок вітрини під FOR UPDATE (дві дії однієї вітрини йдуть по черзі), тоді
    `remaining`; 0 — `settings.Refused` з `Refusal("limit", kind)`. Подію виду пише сама дія після цього."""
    _created_at(tx, showcase, lock=True)
    if remaining(tx, showcase, kind) == 0:
        raise settings.Refused(Refusal(ErrorCode.LIMIT, kind))
