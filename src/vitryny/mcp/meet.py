"""Tool `request`: запит на знайомство (картка 51, `meet/request.py`).

Номер вітрини — лише з token (`auth/token.py: Access`). Бере `card`, `other`, `words`, `lang`. Замок 1 — схема
(`inputs.ChoiceField` з мовами словника); решту перевіряє `meet`.
"""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.meet import request as meet
from vitryny.out.encode import Value
from vitryny.out.errors import Refusal
from vitryny.store import db


class NoAccess(Exception):
    """`request` без token: `mcp/server.py` таких викликів не пропускає."""


def request(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("request: без token")
    # Відмова Model Armor теж фіксує транзакцію: рядок `human_text` і подія `text.screened` лишаються (картка 55).
    with db.connect() as conn, db.transaction(conn) as tx:
        return meet.send(tx, access.showcase, arguments)
