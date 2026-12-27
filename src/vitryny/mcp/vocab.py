"""Tool `vocab`: перелік кодів і наших назв, щоб agent добрав коди до слів людини.

`list` — `kinds`, `langs`, `countries` чи інша група словника → коди й назви з таблиці `code`; `terms` — строки
картки в днях (`settings/start.py: CARD_TERMS`); `groups` — групи словника і скільки в кожній кодів, без назв.
Невідомий перелік — відмова `code`, поле `list`; назву, що прийшла, відповідь не повторює: назва групи у відповіді —
з бази.
"""

from collections.abc import Mapping

from vitryny import vocab
from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Num
from vitryny.settings.start import CARD_TERMS
from vitryny.store import db

FIELD = "list"
COUNT_HI = 2**31 - 1
_TERMS, _GROUPS = Code("terms"), Code("groups")


class NoAccess(Exception):
    """`vocab` без token: `mcp/server.py` таких викликів не пропускає."""


def vocab_list(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("vocab: без token")
    name = arguments.get(FIELD)
    if name == _TERMS.value:
        return {"list": _TERMS, "days": tuple(Num(days, 1, max(CARD_TERMS)) for days in CARD_TERMS)}
    with db.connect() as conn:
        groups = vocab.groups(conn)
        if name == _GROUPS.value:
            return {
                "list": _GROUPS,
                "items": tuple({"code": grp, "count": Num(count, 1, COUNT_HI)} for grp, count in groups),
            }
        found = next((grp for grp, _ in groups if grp.value == name), None)
        if found is None:
            return Refusal(ErrorCode.CODE, FIELD)
        items = vocab.group(conn, found.value)
    return {"list": found, "items": tuple({"code": code, "label": label} for code, label in items)}
