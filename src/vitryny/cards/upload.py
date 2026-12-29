"""Одноразова адреса для малюнка картки (картка 44; Docs/architecture.md, «Tools для agents», `upload_link`; Docs/flow.md,
«Малюнок»).

`link` — `upload_link` у транзакції tool: `card` — номер c- своєї картки. Не номер c- чи картки немає — `absence`,
`card`; чужа — `ownership`, `card`; не `active` — `state`, `card`. Інакше — новий рядок `token` kind `upload`
(`ids.secret()`, у базі sha256): вітрина й програма, що попросили, і картка (як token kind `view`, картка 40), і подія
`upload.issued` (refs c-, k-). Кожен виклик — нова адреса. Відповідь — `{"link": Link}` на `/u/РЯДОК`.

`put(secret, data)` — `PUT /u/РЯДОК`: рядок не того виду чи token немає — `token` без події. Адресу витрачає перший
PUT, хай який підсумок: token береться `FOR UPDATE` і йому ставиться `revoked_at` у тій самій транзакції, що пише
подію, тож другий PUT (і одночасний) дає `token`. Уже витрачена, старша за `LIFETIME` чи картка вже не `active` —
`token` з подією `upload.used` (codes token). Інакше — `human/image.py: put_image` (via — програма з token):
`{"state": accepted}` чи відмова (`size`, `format`, `rejection`, `fault`) з полем `picture`; номера `h-` у відповіді
немає (малюнок — лише для людей).
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import psycopg

from vitryny.base import ids
from vitryny.cards.publish import ACTIVE
from vitryny.human import image
from vitryny.human.put import ACCEPTED
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Link
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

UPLOAD_KIND = "upload"
CARD = "card"
PATH = "/u/"
# Скільки живе невикористана адреса: одноразовий код (безпека, як код OAuth у `auth/token.py`), рішення картки 44.
LIFETIME = timedelta(hours=1)
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")


def link(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Адреса для малюнка своєї картки `card` (вітрина `showcase`, програма `client`): `{"link": Link}` чи відмова."""
    try:
        card = Id("c", ids.parse("c", arguments.get(CARD)))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, CARD)
    row = tx.execute("SELECT showcase, state FROM card WHERE id = %s", (card.value,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    owner, state = row
    if owner != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, CARD)
    if state != ACTIVE:
        return Refusal(ErrorCode.STATE, CARD)
    secret = ids.secret()
    tx.execute(
        "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
        " last_seen, calls, revoked_at, card) VALUES (%s, %s, %s, %s, NULL, NULL, NULL, %s, NULL, 0, NULL, %s)",
        (ids.digest(secret), UPLOAD_KIND, showcase.value, client.value, datetime.now(UTC), card.value),
    )
    append(tx, EventType.UPLOAD_ISSUED, showcase=showcase, refs=(card, client))
    return {"link": Link(PATH + secret)}


def put(secret: str, data: bytes) -> Value | Refusal:
    """`PUT /u/РЯДОК` з тілом `data` (той, хто кличе, читає не більше межі й одного байта): запис чи відмова."""
    if _SECRET.fullmatch(secret) is None:
        return Refusal(ErrorCode.TOKEN, None)
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "SELECT t.showcase, t.client, t.card, t.created_at, t.revoked_at, c.showcase, c.state FROM token t"
            " JOIN card c ON c.id = t.card WHERE t.hash = %s AND t.kind = %s FOR UPDATE OF t",
            (ids.digest(secret), UPLOAD_KIND),
        ).fetchone()
        if row is None:
            return Refusal(ErrorCode.TOKEN, None)
        asker, client, card, created_at, revoked_at, owner, state = row
        target = image.Target(Id("c", str(card)), Id("a", str(owner)))
        via = Id("k", str(client))
        if revoked_at is not None:
            image.used(tx, target, via, ErrorCode.TOKEN.value)
            return Refusal(ErrorCode.TOKEN, None)
        tx.execute("UPDATE token SET revoked_at = %s WHERE hash = %s", (now, ids.digest(secret)))
        fresh = isinstance(created_at, datetime) and created_at > now - LIFETIME
        if not fresh or state != ACTIVE or asker != owner:
            image.used(tx, target, via, ErrorCode.TOKEN.value)
            return Refusal(ErrorCode.TOKEN, None)
        result = image.put_image(tx, target, data, via)
    if isinstance(result, Refusal):
        return result
    if result.state != ACCEPTED:
        return Refusal(ErrorCode.REJECTION, image.FIELD)
    return {"state": Code(result.state)}
