"""Аргументи й голоси Майстерні (картка 29; Docs/architecture.md, «Майстерня» і «Голоси»).

`argue` — `idea_argue` у транзакції tool: аргумент «за» чи «проти» ідеї текстом учасника через
`human/member.py: take` (межа — лише Model Armor). Ідея — рядок під `FOR UPDATE`, тож два виклики однієї ідеї
йдуть по черзі. Немає ідеї — `absence`, `idea`; ідея не `open` і не `voting` — `state`, `idea`; та сама вітрина
ту саму сторону вдруге — `repetition`, `side`. Ці відмови — до тексту, нічого не пишуть. Відмова Model Armor лишає
рядок `human_text` і подію `text.screened` (tool фіксує транзакцію), аргументу немає. Аргумент — рядок `argument` і
подія `idea.argued`: showcase; refs — k- і h-; codes — сторона, мова; nums — `idea`. Тексту в журналі немає.

`vote` — `vote`: один голос вітрини на ідею, `by` — людина чи agent (так позначає agent, сервер вірить). Ідея не
`open` і не `voting` — `state`, `idea`; другий голос тієї самої вітрини — `repetition`, `idea`. Голос — рядок `vote`
і подія `vote.cast`: showcase; refs — k- (програма з token: за нею картка 36 знайде голоси OpenClaw власника);
codes — сторона, хто; nums — `idea`. Відповідь — голоси ідеї за й проти, людей і agents окремо.

Порогів і строків немає (картка 73): аргументи голосування не відкривають, голосування не закінчується само;
вирішує оператор (картка 35).
"""

from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg

from vitryny.human import member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num
from vitryny.workshop.ideas import BY, NUMBER_HI, OPEN, SIDES, VOTING, tally

Connection = psycopg.Connection[tuple[object, ...]]

PURPOSE = "argument"  # призначення тексту: `human/put.py: PURPOSES`
IDEA = "idea"
SIDE = "side"
WORDS = "words"
LANG = "lang"
VOTE_BY = "by"
_LIVE = (OPEN, VOTING)  # стани, у яких ідея приймає аргументи й голоси


def _idea(tx: Connection, idea: object) -> str | Refusal:
    """Стан ідеї `idea` під `FOR UPDATE` чи відмова: немає — `absence`, не `open` і не `voting` — `state`."""
    if isinstance(idea, bool) or not isinstance(idea, int):
        return Refusal(ErrorCode.TYPE, IDEA)
    row = tx.execute("SELECT state FROM idea WHERE number = %s FOR UPDATE", (idea,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, IDEA)
    state = str(row[0])
    if state not in _LIVE:
        return Refusal(ErrorCode.STATE, IDEA)
    return state


def argue(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Аргумент вітрини `showcase` у транзакції `tx`: `{"idea": N, "state": …}` чи відмова з нашим полем."""
    number = arguments.get(IDEA)
    state = _idea(tx, number)
    if isinstance(state, Refusal):
        return state
    assert isinstance(number, int)
    side = arguments.get(SIDE)
    if side not in SIDES:
        return Refusal(ErrorCode.CODE, SIDE)
    assert isinstance(side, str)
    seen = tx.execute(
        "SELECT 1 FROM argument WHERE idea = %s AND showcase = %s AND side = %s", (number, showcase.value, side)
    ).fetchone()
    if seen is not None:
        return Refusal(ErrorCode.REPETITION, SIDE)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    if not isinstance(words, str):
        return Refusal(ErrorCode.TYPE, WORDS)
    if not isinstance(lang, str):
        return Refusal(ErrorCode.CODE, LANG)
    taken = member.take(tx, showcase, words, lang, PURPOSE, WORDS)
    if isinstance(taken, Refusal):
        return taken
    tx.execute(
        "INSERT INTO argument (idea, showcase, side, words, lang, at) VALUES (%s, %s, %s, %s, %s, %s)",
        (number, showcase.value, side, taken.value, lang, datetime.now(UTC)),
    )
    idea = Num(number, 1, NUMBER_HI)
    append(
        tx,
        EventType.IDEA_ARGUED,
        showcase=showcase,
        refs=(client, taken),
        codes=(Code(side), Code(lang)),
        nums={"idea": idea},
    )
    return {"idea": idea, "state": Code(state)}


def vote(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Голос вітрини `showcase` у транзакції `tx`: голоси ідеї за й проти, людей і agents окремо, чи відмова."""
    number = arguments.get(IDEA)
    state = _idea(tx, number)
    if isinstance(state, Refusal):
        return state
    assert isinstance(number, int)
    side, by = arguments.get(SIDE), arguments.get(VOTE_BY)
    if side not in SIDES:
        return Refusal(ErrorCode.CODE, SIDE)
    if by not in BY:
        return Refusal(ErrorCode.CODE, VOTE_BY)
    assert isinstance(side, str) and isinstance(by, str)
    seen = tx.execute("SELECT 1 FROM vote WHERE idea = %s AND showcase = %s", (number, showcase.value)).fetchone()
    if seen is not None:
        return Refusal(ErrorCode.REPETITION, IDEA)
    tx.execute(
        "INSERT INTO vote (idea, showcase, side, by, at) VALUES (%s, %s, %s, %s, %s)",
        (number, showcase.value, side, by, datetime.now(UTC)),
    )
    append(
        tx,
        EventType.VOTE_CAST,
        showcase=showcase,
        refs=(client,),
        codes=(Code(side), Code(by)),
        nums={"idea": Num(number, 1, NUMBER_HI)},
    )
    return tally(tx, [number])[number]
