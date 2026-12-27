"""Tool `my_page`: посилання на сторінку «Your apps» (`/agents`, картка 18; Docs/architecture.md, «Tools для agents»).

Аргументів немає. Сторінку відкриває людина своїм passkey (`pages/session.py`); agent лише передає посилання —
token на сторінку не пускає.
"""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.values import Link


class NoAccess(Exception):
    """`my_page` без token: `mcp/server.py` таких викликів не пропускає."""


def my_page(access: Access | None, _: Mapping[str, object]) -> Value:
    if access is None:
        raise NoAccess("my_page: без token")
    return {"page": Link("/agents")}
