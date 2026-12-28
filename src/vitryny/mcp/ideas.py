"""Tools `idea_add` і `ideas`: ідеї Майстерні текстом автора (картка 28, `workshop/ideas.py`); `idea_argue` і `vote`:
аргументи текстом і голоси (картка 29, `workshop/votes.py`).

Номер вітрини й програми — лише з token (`auth/token.py: Access`). `idea_add` бере `topic`, `words`, `lang` і за
бажанням `version_of` або `combines`; `ideas` — `topic` і `state`. Замок 1 — схема
(`inputs.ChoiceField` з чинними темами й мовами словника); решту перевіряє `workshop`. `idea_argue` бере `idea`,
`side`, `words`, `lang`; `vote` — `idea`, `side`, `by`.
"""

from collections.abc import Mapping

from vitryny import vocab
from vitryny.auth.token import Access
from vitryny.human.put import LANGS
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.retrieval.client import RetrievalFailed
from vitryny.store import db
from vitryny.workshop import ideas as workshop
from vitryny.workshop import votes

STATES = workshop.STATES
SIDES = workshop.SIDES
BY = workshop.BY


class NoAccess(Exception):
    """Tool Майстерні без token: `mcp/server.py` таких викликів не пропускає."""


def lang_codes() -> tuple[str, ...]:
    """Коди мов словника (група `langs`) для схеми `idea_add`."""
    with db.connect() as conn:
        return tuple(code.value for code, _ in vocab.group(conn, LANGS))


def idea_add(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("idea_add: без token")
    # Відмова Model Armor теж фіксує транзакцію: рядок `human_text` і подія `text.screened` лишаються (картка 55).
    # Вектор — між транзакціями: виклики Google не йдуть під замком журналу (Docs/conventions.md, «Журнал»).
    with db.connect() as conn:
        with db.transaction(conn) as tx:
            screened = workshop.screen(tx, access.showcase, arguments)
        if isinstance(screened, Refusal):
            return screened
        try:
            vector = workshop.vector(screened)
            with db.transaction(conn) as tx:
                return workshop.add(tx, access.showcase, access.client, screened, vector)
        except RetrievalFailed:
            return Refusal(ErrorCode.FAULT)


def ideas(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("ideas: без token")
    topic, state = arguments.get(workshop.TOPIC), arguments.get("state")
    if not isinstance(topic, str) or not isinstance(state, str):
        return Refusal(ErrorCode.TYPE, workshop.TOPIC if not isinstance(topic, str) else "state")
    with db.connect() as conn:
        return workshop.listed(conn, topic, state)


def idea_argue(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("idea_argue: без token")
    # Як і `idea_add`: відмова Model Armor фіксує транзакцію з рядком `human_text` і подією `text.screened`.
    with db.connect() as conn, db.transaction(conn) as tx:
        return votes.argue(tx, access.showcase, access.client, arguments)


def vote(access: Access | None, arguments: Mapping[str, object]) -> Value | Refusal:
    if access is None:
        raise NoAccess("vote: без token")
    with db.connect() as conn, db.transaction(conn) as tx:
        return votes.vote(tx, access.showcase, access.client, arguments)
