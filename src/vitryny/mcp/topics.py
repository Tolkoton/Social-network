"""Tools `topics` і `subscribe`: теми Майстерні й підписки вітрини (картка 26, `workshop/topics.py`).

Номер вітрини й програми — лише з token (`auth/token.py: Access`). `topics` аргументів не має; `subscribe` бере
`topics` — список кодів тем або `["all"]` (замок 1 — `inputs.CodeListField` з чинними темами). Сервіси в питанні
довіри — ввімкнені зараз (`auth/accounts.py: enabled`).
"""

from collections.abc import Mapping

from vitryny.auth import accounts
from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.errors import Refusal
from vitryny.store import db
from vitryny.workshop import topics as workshop

FIELD = workshop.FIELD
ALL = workshop.ALL


class NoAccess(Exception):
    """`topics` чи `subscribe` без token: `mcp/server.py` таких викликів не пропускає."""


def topic_codes() -> tuple[str, ...]:
    """Чинні коди тем для схеми `subscribe`."""
    with db.connect() as conn:
        return workshop.codes(conn)


def topics(access: Access | None, _: Mapping[str, object]) -> Value:
    if access is None:
        raise NoAccess("topics: без token")
    with db.connect() as conn:
        return workshop.record(conn, access.showcase, accounts.enabled())


def subscribe(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("subscribe: без token")
    asked = arguments.get(FIELD, [])
    codes = [str(code) for code in asked] if isinstance(asked, list) else []
    with db.connect() as conn, db.transaction(conn) as tx:
        return workshop.subscribe(tx, access.showcase, access.client, codes)
