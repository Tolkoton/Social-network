"""Посилання на сторінку оригіналу картки (картка 40; Docs/architecture.md, «Як людина бачить чужі малюнки» і
«Tools для agents», `view_link`).

`link` — `view_link` у транзакції tool: `card` — номер c- будь-якої вітрини. Не номер c- чи картки немає —
`absence`, `card`; картка не `active` — `state`, `card`. Інакше — новий рядок `token` kind `view` (`ids.secret()`,
у базі sha256): вітрина й програма, що попросили, і картка; строку немає — сторінка без сесії passkey нічого не
відкриває. Кожен виклик — новий token. Відповідь — `{"link": Link}` на `/v/РЯДОК`. Подій немає: посилання нічого не
міняє у вітринах (як і сесія сторінок), а token не відтворюються (`ops/replay.py`).

`opened(tx, secret)` — картка за рядком з адреси: token kind `view`, не відкликаний, картка `active` → `Opened`;
рядок не того виду, token немає чи картка вже не `active` — None.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.cards.publish import ACTIVE
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Link

Connection = psycopg.Connection[tuple[object, ...]]

VIEW_KIND = "view"
CARD = "card"
PATH = "/v/"
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


@dataclass(frozen=True)
class Opened:
    """Картка для сторінки оригіналу: номер, вітрина, вид, текст (h-) і його мова, мови, країна, до якого часу."""

    card: Id
    showcase: Id
    kind: Code
    words: Id
    lang: Code
    langs: tuple[Code, ...]
    country: Code | None
    expires_at: datetime


def link(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Посилання на картку `card` для вітрини `showcase` (програма `client`): `{"link": Link}` чи відмова з полем."""
    try:
        card = Id("c", ids.parse("c", arguments.get(CARD)))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, CARD)
    row = tx.execute("SELECT state FROM card WHERE id = %s", (card.value,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    if row[0] != ACTIVE:
        return Refusal(ErrorCode.STATE, CARD)
    secret = ids.secret()
    now = datetime.now(UTC)
    tx.execute(
        "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
        " last_seen, calls, revoked_at, card) VALUES (%s, %s, %s, %s, NULL, NULL, NULL, %s, NULL, 0, NULL, %s)",
        (ids.digest(secret), VIEW_KIND, showcase.value, client.value, now, card.value),
    )
    return {"link": Link(PATH + secret)}


def opened(tx: Connection, secret: str) -> Opened | None:
    """Картка за рядком `secret` з `/v/…`: живий token kind `view` і картка `active`; інакше None."""
    if _SECRET.fullmatch(secret) is None:
        return None
    row = tx.execute(
        "SELECT c.id, c.showcase, c.kind, c.words, c.lang, c.langs, c.country, c.expires_at FROM token t"
        " JOIN card c ON c.id = t.card WHERE t.hash = %s AND t.kind = %s AND t.revoked_at IS NULL AND c.state = %s",
        (ids.digest(secret), VIEW_KIND, ACTIVE),
    ).fetchone()
    if row is None:
        return None
    number, owner, kind, words, lang, langs, country, expires_at = row
    if not isinstance(langs, list) or not isinstance(expires_at, datetime):
        raise Broken("view: рядок card не того виду")
    try:
        return Opened(
            Id("c", str(number)),
            Id("a", str(owner)),
            Code(str(kind)),
            Id("h", str(words)),
            Code(str(lang)),
            tuple(Code(str(item)) for item in langs),
            None if country is None else Code(str(country)),
            expires_at,
        )
    except ValueError:
        raise Broken("view: рядок card не того виду") from None
