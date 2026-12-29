"""Запит на знайомство (картка 51; Docs/architecture.md, «Tools для agents»): tool `request`.

`send` — у транзакції tool (`mcp/meet.py`). Порядок: номери `card` і `other` (не номер c- — `absence`); рядки обох
карток під `FOR UPDATE`, спершу менший номер — тож два запити між тими самими картками йдуть по черзі. `card` — своя
картка `active` (немає — `absence`, чужа — `ownership`, не `active` — `state`); `other` — картка `active` іншої
вітрини (немає — `absence`, своя — `ownership`, не `active` — `state`). Між цими двома картками (у будь-який бік) уже
є `pending` — `repetition`, поле `other`. Лише тоді текст через `human/member.py: take` (призначення `request`, межа —
лише Model Armor): не пропустив — `rejection`, поле `words`, запиту немає, а рядок `human_text` і подія
`text.screened` лишаються (tool фіксує транзакцію; на них спирається репутація, картка 55).

Денних лімітів, новачків, строку запиту й паузи після відмови немає (картка 73). Запит — рядок `request` у стані
`pending` і подія `request.sent`: showcase — відправник; refs — r-, c- відправника, c- отримувача, a- отримувача,
h- тексту; codes — мова тексту. Тексту в журналі й у відповіді немає: отримувач побачить його дослівно, мовою автора,
у `member_text` (`inbox`, картка 52). Відповідь — `{"request": r-, "state": "pending"}`.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.human import member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id

Connection = psycopg.Connection[tuple[object, ...]]

CARD = "card"
OTHER = "other"
WORDS = "words"
LANG = "lang"
PURPOSE = "request"  # призначення тексту: `human/put.py: PURPOSES`
ACTIVE = "active"  # стан картки, з якою можна знайомитися (`cards/publish.py: ACTIVE`; `meet` не імпортує `cards`)
PENDING = "pending"


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


def _number(value: object) -> Id | None:
    try:
        return Id("c", ids.parse("c", value))
    except ValueError:
        return None


def send(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Запит вітрини `showcase` у транзакції `tx`: `{"request": r-, "state": "pending"}` чи відмова з нашим полем."""
    card = _number(arguments.get(CARD))
    if card is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    other = _number(arguments.get(OTHER))
    if other is None:
        return Refusal(ErrorCode.ABSENCE, OTHER)
    rows = tx.execute(
        "SELECT id, showcase, state FROM card WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
        ([card.value, other.value],),
    ).fetchall()
    found: dict[str, tuple[str, str]] = {}
    for number, owner, state in rows:
        if not isinstance(number, str) or not isinstance(owner, str) or not isinstance(state, str):
            raise Broken("request: рядок card не того виду")
        found[number] = (owner, state)
    if card.value not in found:
        return Refusal(ErrorCode.ABSENCE, CARD)
    owner, state = found[card.value]
    if owner != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, CARD)
    if state != ACTIVE:
        return Refusal(ErrorCode.STATE, CARD)
    if other.value not in found:
        return Refusal(ErrorCode.ABSENCE, OTHER)
    recipient, state = found[other.value]
    if recipient == showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, OTHER)
    if state != ACTIVE:
        return Refusal(ErrorCode.STATE, OTHER)
    seen = tx.execute(
        "SELECT 1 FROM request WHERE state = %s"
        " AND ((from_card = %s AND to_card = %s) OR (from_card = %s AND to_card = %s))",
        (PENDING, card.value, other.value, other.value, card.value),
    ).fetchone()
    if seen is not None:
        return Refusal(ErrorCode.REPETITION, OTHER)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    if not isinstance(words, str):
        return Refusal(ErrorCode.TYPE, WORDS)
    if not isinstance(lang, str):
        return Refusal(ErrorCode.CODE, LANG)
    taken = member.take(tx, showcase, words, lang, PURPOSE, WORDS)
    if isinstance(taken, Refusal):
        return taken
    number = Id("r", ids.new("r"))
    to_showcase = Id("a", recipient)
    tx.execute(
        "INSERT INTO request (id, from_card, to_card, from_showcase, to_showcase, words, state, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            number.value,
            card.value,
            other.value,
            showcase.value,
            to_showcase.value,
            taken.value,
            PENDING,
            datetime.now(UTC),
        ),
    )
    append(
        tx,
        EventType.REQUEST_SENT,
        showcase=showcase,
        refs=(number, card, other, to_showcase, taken),
        codes=(Code(lang),),
    )
    return {"request": number, "state": Code(PENDING)}
