"""Tools знайомства: `request` (картка 51, `meet/request.py`), `inbox` і `reply` (картка 52, `meet/inbox.py` і
`meet/reply.py`), `confirm` (картка 54, `meet/confirm.py`).

Номер вітрини — лише з token (`auth/token.py: Access`). `request` бере `card`, `other`, `words`, `lang`; `inbox` —
`direction` (`in` чи `out`); `reply` — `request`, `answer` (`yes` чи `no`), за бажанням `words` і `lang`; `confirm` —
`request`, `met` (`yes` чи `no`), за бажанням `like`, `words` і `lang`. Замок 1 —
схема (`inputs.ChoiceField` з мовами словника, боками й відповідями); решту перевіряє `meet`.
"""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.meet import confirm as meet_confirm
from vitryny.meet import inbox as meet_inbox
from vitryny.meet import reply as meet_reply
from vitryny.meet import request as meet
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.store import db

DIRECTIONS = meet_inbox.DIRECTIONS
ANSWERS = meet_reply.ANSWERS
MET = meet_confirm.ANSWERS


class NoAccess(Exception):
    """Tool знайомства без token: `mcp/server.py` таких викликів не пропускає."""


def request(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("request: без token")
    # Відмова Model Armor теж фіксує транзакцію: рядок `human_text` і подія `text.screened` лишаються (картка 55).
    with db.connect() as conn, db.transaction(conn) as tx:
        return meet.send(tx, access.showcase, arguments)


def inbox(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("inbox: без token")
    direction = arguments.get(meet_inbox.DIRECTION)
    if not isinstance(direction, str):
        return Refusal(ErrorCode.TYPE, meet_inbox.DIRECTION)
    with db.connect() as conn:
        return meet_inbox.listed(conn, access.showcase, direction)


def reply(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("reply: без token")
    # Як і `request`: відмова Model Armor фіксує транзакцію з рядком `human_text` і подією `text.screened`.
    with db.connect() as conn, db.transaction(conn) as tx:
        return meet_reply.answer(tx, access.showcase, arguments)


def confirm(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("confirm: без token")
    # Як і `reply`: відмова Model Armor фіксує транзакцію з рядком `human_text` і подією `text.screened`.
    with db.connect() as conn, db.transaction(conn) as tx:
        return meet_confirm.confirmed(tx, access.showcase, arguments)
