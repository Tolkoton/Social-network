"""Tool `vocab`: переліки, з яких agent вибирає для картки (картка 01b: кодів змісту немає).

`list` — `kinds`, `langs`, `countries` → коди й назви з таблиці `code`; `terms` — строки картки в днях
(`settings/start.py: CARD_TERMS`). Інший перелік — і `groups`, і групи змісту, що лишилися в таблиці (`vn vocab
load` коду не прибирає), — відмова `code`, поле `list`; назву, що прийшла, відповідь не повторює: назва переліку у
відповіді — наш код.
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
_TERMS = Code("terms")
# Переліки з таблиці `code`, які tool віддає (групи `vocab/data/kinds.toml`, `langs.toml`, `countries.toml`).
LISTS = (Code("kinds"), Code("langs"), Code("countries"))


class NoAccess(Exception):
    """`vocab` без token: `mcp/server.py` таких викликів не пропускає."""


def vocab_list(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("vocab: без token")
    name = arguments.get(FIELD)
    if name == _TERMS.value:
        return {"list": _TERMS, "days": tuple(Num(days, 1, max(CARD_TERMS)) for days in CARD_TERMS)}
    found = next((listed for listed in LISTS if listed.value == name), None)
    if found is None:
        return Refusal(ErrorCode.CODE, FIELD)
    with db.connect() as conn:
        items = vocab.group(conn, found.value)
    return {"list": found, "items": tuple({"code": code, "label": label} for code, label in items)}
