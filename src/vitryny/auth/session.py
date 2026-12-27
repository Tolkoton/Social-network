"""Вхід людини на сторінки під ключем (картка 18; Docs/architecture.md, «Що відкриває token, а що passkey»).

Сесія — рядок `token` kind `page`: sha256 разового рядка (`ids.secret()`), вітрина, без програми й `resource`.
Видає її `auth/passkey.py: signin` у тій самій транзакції, що й новий `sign_count`, — `issue`. Сам рядок іде лише в
cookie людини (`pages/session.py`). `showcase(secret)` — вітрина живої сесії: не відкликана, вітрина active,
`last_seen` не старший за `PAGE_SESSION_MINUTES`; той самий запит пересуває `last_seen` — вхід діє від останньої
дії, а не від входу. Подій немає: вхід людини на свою сторінку в журнал не йде.

`apps(showcase)` — програми вітрини для сторінки «Your apps»: ті, що мають невідкликаний token kind access, refresh
чи key; вид програми (`client.kind`: dcr, cimd, key — код для Muse), назва з реєстрації чи документа CIMD (чужий
текст — лише для сторінки), адреса документа CIMD чи перша адреса повернення (з неї сторінка бере хост, коли назви
немає) і останній `last_seen` її token. `keys(showcase)` —
`credential_id` passkey вітрини й чи синхронізується хоч один.

`disconnect(showcase, client)` — вимкнути програму вітрини (картка 19): в одній транзакції `revoked_at` усім
невідкликаним token kind access, refresh і key цієї програми для цієї вітрини й подія `client.disconnected`
(showcase і refs a-, k-). Таких token немає — нічого не записано, False. Token інших програм і сесії сторінок живі.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from vitryny.base import ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Id
from vitryny.settings.start import PAGE_SESSION_MINUTES
from vitryny.store import db

PAGE_KIND = "page"
_APP_KINDS = ("access", "refresh", "key")
_ACTIVE = "active"
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class App:
    """Програма вітрини на сторінці «Your apps»."""

    client: Id
    kind: str
    name: str | None
    address: str | None
    last_seen: datetime | None


@dataclass(frozen=True)
class Keys:
    """Ключі вітрини: `credential_id` (для `excludeCredentials`) і чи синхронізується хоч один."""

    ids: tuple[str, ...]
    backed_up: bool


def issue(tx: psycopg.Connection[tuple[object, ...]], showcase: Id, now: datetime) -> str:
    """Нова сесія вітрини в транзакції `tx`: у базі — sha256; повертає сам рядок для cookie."""
    secret = ids.secret()
    tx.execute(
        "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
        " last_seen, calls, revoked_at) VALUES (%s, %s, %s, NULL, NULL, NULL, NULL, %s, %s, 0, NULL)",
        (ids.digest(secret), PAGE_KIND, showcase.value, now, now),
    )
    return secret


def showcase(secret: str) -> Id | None:
    """Вітрина живої сесії й новий `last_seen`; рядок не такий, сесії немає, минула чи вітрина не active — None."""
    if _SECRET.fullmatch(secret) is None:
        return None
    now = datetime.now(UTC)
    with db.connect() as conn:
        row = conn.execute(
            "UPDATE token SET last_seen = %s, calls = calls + 1 WHERE hash = %s AND kind = %s AND revoked_at IS NULL"
            " AND last_seen > %s AND showcase IN (SELECT id FROM showcase WHERE state = %s) RETURNING showcase",
            (now, ids.digest(secret), PAGE_KIND, now - timedelta(minutes=PAGE_SESSION_MINUTES), _ACTIVE),
        ).fetchone()
    if row is None:
        return None
    try:
        return Id("a", str(row[0]))
    except ValueError:
        return None


def apps(owner: Id) -> list[App]:
    """Програми вітрини з невідкликаним token kind access, refresh чи key; найсвіжіші згори."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT c.id, c.kind, c.name, COALESCE(c.cimd_url, c.redirect_uris[1]), max(t.last_seen) FROM token t"
            " JOIN client c ON c.id = t.client WHERE t.showcase = %s AND t.kind = ANY(%s) AND t.revoked_at IS NULL"
            " GROUP BY c.id, c.kind, c.name, c.cimd_url, c.redirect_uris"
            " ORDER BY max(t.last_seen) DESC NULLS LAST, c.id",
            (owner.value, list(_APP_KINDS)),
        ).fetchall()
    found: list[App] = []
    for client, kind, name, address, seen in rows:
        try:
            number = Id("k", str(client))
        except ValueError:
            continue
        found.append(
            App(
                number,
                str(kind),
                name if isinstance(name, str) else None,
                address if isinstance(address, str) else None,
                seen if isinstance(seen, datetime) else None,
            )
        )
    return found


def keys(owner: Id) -> Keys:
    """`credential_id` passkey вітрини (за часом створення) і чи `backed_up` хоч у одного."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT credential_id, backed_up FROM passkey WHERE showcase = %s ORDER BY created_at, credential_id",
            (owner.value,),
        ).fetchall()
    return Keys(tuple(str(row[0]) for row in rows), any(row[1] is True for row in rows))


def disconnect(owner: Id, client: Id) -> bool:
    """Відкликати token kind access, refresh і key програми `client` для вітрини `owner` і записати
    `client.disconnected` — одна транзакція; невідкликаних таких token немає — False, нічого не записано."""
    with db.connect() as conn, db.transaction(conn) as tx:
        revoked = tx.execute(
            "UPDATE token SET revoked_at = %s WHERE showcase = %s AND client = %s AND kind = ANY(%s)"
            " AND revoked_at IS NULL",
            (datetime.now(UTC), owner.value, client.value, list(_APP_KINDS)),
        ).rowcount
        if revoked < 1:
            raise psycopg.Rollback()
        append(tx, EventType.CLIENT_DISCONNECTED, showcase=owner, refs=(owner, client))
    return revoked > 0
