"""Зняття своєї картки і свої картки для `me` (картка 39).

`withdraw` — `card_withdraw` у транзакції tool: картка — рядок під `FOR UPDATE`, тож два зняття тієї самої йдуть по
черзі. Не номер c- чи картки немає — `absence`, `card`; чужа — `ownership`, `card`; уже не `active` — `state`, `card`.
Знята картка — стан `withdrawn` в об'єкті колекції без `text` (`cards/index.py: set_state`, картка 41), тоді стан
`withdrawn` у базі (постійний запит знімається разом із карткою: `standing` — false, картка 43) і подія
`card.withdrawn`: showcase; refs — c-. Відповідь — номер і стан. Збій Agent Retrieval —
`RetrievalFailed` (tool відповідає `fault`, транзакцію відкочено, картка лишається `active`).

`mine` — свої картки вітрини, новіші першими: номер, вид, стан, `until` — день, до якого діє (з `expires_at`, UTC),
і для `active` — `page`, адреса сторінки на відкритому сайті (`cards/address.py`, картка 65; порожнє `SITE_URL` —
поля немає), а для знятої оператором (`removed`, картка 69) — `removed_for`, причина (`illegal`, `terms`, `age`).
Тексту в `me` немає.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.cards import address, index
from vitryny.cards.publish import ACTIVE, WITHDRAWN
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Day, Id

Connection = psycopg.Connection[tuple[object, ...]]

CARD = "card"


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


def withdraw(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Зняти картку вітрини `showcase` у транзакції `tx`: `{"card": c-, "state": withdrawn}` чи відмова з полем."""
    try:
        card = Id("c", ids.parse("c", arguments.get(CARD)))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, CARD)
    row = tx.execute("SELECT showcase, state, kind FROM card WHERE id = %s FOR UPDATE", (card.value,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    owner, state, kind = row
    if owner != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, CARD)
    if state != ACTIVE:
        return Refusal(ErrorCode.STATE, CARD)
    if not isinstance(kind, str):
        raise Broken("card_withdraw: вид не рядок")
    # Об'єкт у колекції — до UPDATE і `append`: замок журналу на час Google не тримається. Об'єкта немає (картка до
    # 41) — знімаємо лише в базі.
    index.set_state(kind, card, WITHDRAWN)
    tx.execute("UPDATE card SET state = %s, standing = false WHERE id = %s", (WITHDRAWN, card.value))
    append(tx, EventType.CARD_WITHDRAWN, showcase=showcase, refs=(card,))
    return {"card": card, "state": Code(WITHDRAWN)}


def mine(tx: Connection, showcase: Id) -> tuple[Value, ...]:
    """Свої картки вітрини `showcase`, новіші першими: `{"card", "kind", "state", "until"}`, `page` для `active` і
    `removed_for` для `removed`."""
    rows = tx.execute(
        "SELECT id, kind, state, expires_at, removed_for FROM card WHERE showcase = %s ORDER BY created_at DESC",
        (showcase.value,),
    ).fetchall()
    cards: list[Value] = []
    for number, kind, state, expires_at, removed_for in rows:
        if not isinstance(number, str) or not isinstance(kind, str) or not isinstance(state, str):
            raise Broken("me: рядок card не того виду")
        if not (removed_for is None or isinstance(removed_for, str)):
            raise Broken("me: removed_for не рядок")
        if not isinstance(expires_at, datetime):
            raise Broken("me: expires_at не час")
        try:
            card = Id("c", number)
            page = address.page(card) if state == ACTIVE else None
            cards.append(
                {
                    "card": card,
                    "kind": Code(kind),
                    "state": Code(state),
                    "until": Day(expires_at.astimezone(UTC).date()),
                    **({} if page is None else {"page": page}),
                    **({} if removed_for is None else {"removed_for": Code(removed_for)}),
                }
            )
        except ValueError:
            raise Broken("me: рядок card не того виду") from None
    return tuple(cards)
