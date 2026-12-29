"""Tool `search` (картка 42, `search/find.py`): видача карток як у Google.

Номер вітрини й програми — лише з token (`auth/token.py: Access`). Три кроки: перша транзакція (`find.plan` — що
шукати чи решта з курсора; читає текст своєї картки), між транзакціями — Google (`find.find`: вектор, гібридний
пошук; виклики Google не йдуть під замком журналу), друга транзакція (`find.page` — відбір бази, сторінка, курсор,
подія `search.made`). Збій Google — `fault`, нічого не записано.
"""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.retrieval.client import RetrievalFailed
from vitryny.search import find
from vitryny.store import db


class NoAccess(Exception):
    """`search` без token: `mcp/server.py` таких викликів не пропускає."""


def search(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("search: без token")
    with db.connect() as conn:
        with db.transaction(conn) as tx:
            asked = find.plan(tx, access.showcase, arguments)
        if isinstance(asked, Refusal):
            return asked
        if isinstance(asked, find.Next):
            with db.transaction(conn) as tx:
                return find.page(tx, access.showcase, access.client, None, asked.rest)
        try:
            found = find.find(asked)
        except RetrievalFailed:
            return Refusal(ErrorCode.FAULT)
        with db.transaction(conn) as tx:
            return find.page(tx, access.showcase, access.client, asked, found)
