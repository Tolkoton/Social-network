"""Tools `idea_add` і `ideas`: ідеї Майстерні текстом автора (картка 28, `workshop/ideas.py`).

Номер вітрини й програми — лише з token (`auth/token.py: Access`). `idea_add` бере `topic`, `words`, `lang` і за
бажанням `lever` з `value`, `version_of` або `combines`; `ideas` — `topic` і `state`. Замок 1 — схема
(`inputs.ChoiceField` з чинними темами й мовами словника); решту перевіряє `workshop`.
"""

from collections.abc import Mapping

from vitryny import vocab
from vitryny.auth.token import Access
from vitryny.human.put import LANGS
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.store import db
from vitryny.workshop import ideas as workshop

STATES = workshop.STATES


class NoAccess(Exception):
    """`idea_add` чи `ideas` без token: `mcp/server.py` таких викликів не пропускає."""


def lang_codes() -> tuple[str, ...]:
    """Коди мов словника (група `langs`) для схеми `idea_add`."""
    with db.connect() as conn:
        return tuple(code.value for code, _ in vocab.group(conn, LANGS))


def idea_add(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("idea_add: без token")
    # Відмова Model Armor теж фіксує транзакцію: рядок `human_text` і подія `text.screened` лишаються (картка 55).
    with db.connect() as conn, db.transaction(conn) as tx:
        return workshop.add(tx, access.showcase, access.client, arguments)


def ideas(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("ideas: без token")
    topic, state = arguments.get(workshop.TOPIC), arguments.get("state")
    if not isinstance(topic, str) or not isinstance(state, str):
        return Refusal(ErrorCode.TYPE, workshop.TOPIC if not isinstance(topic, str) else "state")
    with db.connect() as conn:
        return workshop.listed(conn, topic, state)
