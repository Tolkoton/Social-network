"""Tool `news`: що нового в темах вітрини з минулого візиту (картка 30, `workshop/news.py`).

Номер вітрини — лише з token (`auth/token.py: Access`). `news` бере `after` — ціле від 0, номер останньої побаченої
події (замок 1 — `inputs.IntField`).
"""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.store import db
from vitryny.workshop import news as workshop

AFTER = workshop.AFTER
SEQ_HI = workshop.SEQ_HI


class NoAccess(Exception):
    """`news` без token: `mcp/server.py` таких викликів не пропускає."""


def news(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("news: без token")
    after = arguments.get(AFTER)
    if isinstance(after, bool) or not isinstance(after, int):
        return Refusal(ErrorCode.TYPE, AFTER)
    with db.connect() as conn:
        return workshop.record(conn, access.showcase, after)
