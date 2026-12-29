"""Нічна робота (картка 47; Docs/architecture.md, «Частини системи» — Нічна робота, «Схема» — Cloud Scheduler).

`run(tx) -> Counts` у транзакції того, хто кличе (`POST /jobs/night` від Cloud Scheduler чи `vn night`). Спершу
`pg_advisory_xact_lock(NIGHT_LOCK)` — ніч одна за раз: сервіс і `vn` ідуть в одну базу. Час — `now()` бази.

Після картки 73 (без вигаданих обмежень) нічна робота знімає лише картки, чий строк минув: строк — єдиний, який дала
сама людина (`term`), — і рахує довіру (картка 55). Голосувань не закриває (строку голосування немає), типів власних
вітрин не рахує й груп «інше» не складає (порогів типів і груп немає).

Картки `active` (і постійні запити — вони теж `active`) з `expires_at` не пізніше за `now()` — під `FOR UPDATE`, по
черзі за строком. Спершу стан `expired` об'єкта кожної в колекції її виду без `text` (`cards/index.py: set_state`;
об'єкта немає — картка до 41 — лише в базі): виклики Google — до першої події, бо замок журналу тримається до
commit. Збій Agent Retrieval на картці — далі не йде: знято ті, що встигли, решта лишається `active` (`left`) до
наступної ночі; пошук і сайт однаково не беруть картку з минулим `expires_at`. Тоді для знятих — стан `expired` у
базі (постійний запит знімається разом із карткою: `standing` — false) і подія `card.expired`: showcase — власник;
refs — c-. Тоді довіра всім вітринам `active` (`rep/trust.py: write`, подія `trust.computed`, таблиця `trust`).
Наприкінці — подія `night.ran` з числами карток (nums `expired`, `left`). Тексту карток у подіях немає.
"""

from dataclasses import dataclass

import psycopg

from vitryny.cards import index
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.values import Id, Num
from vitryny.rep import trust
from vitryny.retrieval.client import RetrievalFailed

Connection = psycopg.Connection[tuple[object, ...]]

NIGHT_LOCK = 2  # `pg_advisory_xact_lock(2)`: 1 — журнал (`log/append.py`), 3 — будівник сайту (`jobs/site/run.py`)
EXPIRED = "expired"
COUNT_HI = 2**31 - 1


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


@dataclass(frozen=True)
class Counts:
    """Числа ночі: `expired` — картки, знято цієї ночі; `left` — строк минув, але не знято (збій Agent Retrieval);
    `trust` — числа `trust.computed`."""

    expired: int
    left: int
    trust: trust.Counts

    def nums(self) -> dict[str, Num]:
        """nums `night.ran`: лише картки (довіра — у своїй події)."""
        return {"expired": Num(self.expired, 0, COUNT_HI), "left": Num(self.left, 0, COUNT_HI)}

    def record(self) -> Value:
        """Запис `out` для відповіді `POST /jobs/night`: числа карток і довіри (`showcases`, `nonzero`)."""
        return {**self.nums(), **self.trust.nums()}


def run(tx: Connection) -> Counts:
    """Одна ніч у транзакції `tx` (див. опис модуля)."""
    tx.execute("SELECT pg_advisory_xact_lock(%s)", (NIGHT_LOCK,))
    rows = tx.execute(
        "SELECT id, showcase, kind FROM card WHERE state = 'active' AND expires_at <= now()"
        " ORDER BY expires_at, id FOR UPDATE"
    ).fetchall()
    due: list[tuple[Id, Id, str]] = []
    for number, owner, kind in rows:
        if not isinstance(number, str) or not isinstance(owner, str) or not isinstance(kind, str):
            raise Broken("night: рядок card не того виду")
        try:
            due.append((Id("c", number), Id("a", owner), kind))
        except ValueError:
            raise Broken("night: рядок card не того виду") from None
    done: list[tuple[Id, Id]] = []
    for card, owner, kind in due:
        try:
            index.set_state(kind, card, EXPIRED)
        except RetrievalFailed:
            break
        done.append((card, owner))
    for card, owner in done:
        tx.execute("UPDATE card SET state = %s, standing = false WHERE id = %s", (EXPIRED, card.value))
        append(tx, EventType.CARD_EXPIRED, showcase=owner, refs=(card,))
    counts = Counts(expired=len(done), left=len(due) - len(done), trust=trust.write(tx))
    append(tx, EventType.NIGHT_RAN, nums=counts.nums())
    return counts
