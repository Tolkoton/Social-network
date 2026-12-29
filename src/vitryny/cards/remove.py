"""Зняття картки оператором (картка 69; Docs/architecture.md, «Видалення, скарги й закон»).

`remove(tx, card, reason)` — `vn cards remove c-… --for illegal|terms|age` в одній транзакції `vn`. Картка — рядок
під `FOR UPDATE`, тож два зняття тієї самої йдуть по черзі. Не номер c- чи картки немає — `absence`, `card`; уже не
`active` — `state`, `card`; причина не з `REASONS` — `code`, `for`; ці відмови нічого не пишуть. Тоді, як
`card_withdraw`: стан `removed` в об'єкті колекції без `text` (`cards/index.py: set_state`) — до запису в базу й до
замка журналу; текст — `human/erase.py: erase` (Cloud Storage, стан `erased`, подія `text.erased`); відмова `erase`
(збій Cloud Storage) — вона ж, у базі нічого не змінено (об'єкт колекції вже `removed`, повтор команди доробить
решту). Далі стан `removed`, `removed_for` і `standing` false, подія `card.removed`: showcase — власник; refs — c-;
codes — `removal.<причина>`. Збій Agent Retrieval — `RetrievalFailed`, транзакцію відкочує той, хто її відкрив.
Agent власника бачить стан і причину в `me` (`cards/withdraw.py: mine`).
"""

from dataclasses import dataclass

import psycopg

from vitryny.base import ids
from vitryny.cards import index
from vitryny.cards.publish import ACTIVE
from vitryny.human.erase import erase
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id

Connection = psycopg.Connection[tuple[object, ...]]

REMOVED = "removed"
REASONS = ("illegal", "terms", "age")
CARD = "card"
FOR = "for"
REMOVAL = "removal"  # префікс кодів причини в журналі: removal.illegal, removal.terms, removal.age


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


@dataclass(frozen=True)
class Removed:
    """Знята картка: номер, стан, причина і стертий текст h-."""

    card: Id
    state: str
    reason: str
    text: Id


def reason_code(reason: str) -> Code:
    """Код причини для журналу: `removal.<причина>`."""
    return Code(f"{REMOVAL}.{reason}")


def remove(tx: Connection, card: str, reason: str) -> Removed | Refusal:
    """Зняти картку `card` з причиною `reason` у транзакції `tx` (див. опис модуля)."""
    if reason not in REASONS:
        return Refusal(ErrorCode.CODE, FOR)
    try:
        number = Id("c", ids.parse("c", card))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, CARD)
    row = tx.execute(
        "SELECT showcase, state, kind, words FROM card WHERE id = %s FOR UPDATE", (number.value,)
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    owner, state, kind, words = row
    if state != ACTIVE:
        return Refusal(ErrorCode.STATE, CARD)
    if not isinstance(owner, str) or not isinstance(kind, str) or not isinstance(words, str):
        raise Broken("vn cards remove: рядок card не того виду")
    index.set_state(kind, number, REMOVED)
    erased = erase(tx, words)
    if isinstance(erased, Refusal):
        return Refusal(erased.code, CARD)
    tx.execute(
        "UPDATE card SET state = %s, removed_for = %s, standing = false WHERE id = %s", (REMOVED, reason, number.value)
    )
    append(tx, EventType.CARD_REMOVED, showcase=Id("a", owner), refs=(number,), codes=(reason_code(reason),))
    return Removed(number, REMOVED, reason, erased)
