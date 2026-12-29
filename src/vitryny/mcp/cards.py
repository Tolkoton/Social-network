"""Tools `card_publish` і `card_withdraw` (картка 39, `cards/publish.py` і `cards/withdraw.py`), `view_link`
(картка 40, `cards/view.py`) і `upload_link` (картка 44, `cards/upload.py`).

Номер вітрини й програми — лише з token (`auth/token.py: Access`). `card_publish` бере `kind`, `words`, `lang`,
`langs`, за бажанням `country`, і `term`; `card_withdraw`, `view_link` і `upload_link` — `card`. Замок 1 — схема (`inputs.ChoiceField` з видами
(з `custom`, картка 46), мовами й країнами словника, `inputs.IntChoiceField` зі строками); решту перевіряє `cards`.
"""

from collections.abc import Mapping

from vitryny import vocab
from vitryny.auth.token import Access
from vitryny.cards import index, publish, upload, view, withdraw
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.retrieval.client import RetrievalFailed
from vitryny.store import db


class NoAccess(Exception):
    """Tool карток без token: `mcp/server.py` таких викликів не пропускає."""


def _group(grp: str) -> tuple[str, ...]:
    with db.connect() as conn:
        return tuple(code.value for code, _ in vocab.group(conn, grp))


def kind_codes() -> tuple[str, ...]:
    """Види карток для схем `card_publish` і `search`: група `kinds`, з `custom` (картка 46)."""
    return _group(publish.KINDS)


def country_codes() -> tuple[str, ...]:
    """Коди країн словника (група `countries`) для схеми `card_publish`."""
    return _group(publish.COUNTRIES)


def card_publish(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("card_publish: без token")
    # Відмова Model Armor теж фіксує транзакцію: рядок `human_text` і подія `text.screened` лишаються (картка 55).
    # Вектор — між транзакціями: виклики Google не йдуть під замком журналу (Docs/conventions.md, «Журнал»).
    with db.connect() as conn:
        with db.transaction(conn) as tx:
            screened = publish.screen(tx, access.showcase, arguments)
        if isinstance(screened, Refusal):
            return screened
        try:
            vector = index.vector(screened.words)
            with db.transaction(conn) as tx:
                return publish.add(tx, access.showcase, access.client, screened, vector)
        except RetrievalFailed:
            # Картки немає — слова стерто з оригіналів (картка 41).
            with db.transaction(conn) as tx:
                publish.drop(tx, screened)
            return Refusal(ErrorCode.FAULT)


def card_withdraw(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("card_withdraw: без token")
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            return withdraw.withdraw(tx, access.showcase, arguments)
    except RetrievalFailed:
        return Refusal(ErrorCode.FAULT)


def view_link(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("view_link: без token")
    with db.connect() as conn, db.transaction(conn) as tx:
        return view.link(tx, access.showcase, access.client, arguments)


def upload_link(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("upload_link: без token")
    with db.connect() as conn, db.transaction(conn) as tx:
        return upload.link(tx, access.showcase, access.client, arguments)
