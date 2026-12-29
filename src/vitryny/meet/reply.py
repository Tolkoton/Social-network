"""Відповідь на запит на знайомство (картка 52; Docs/architecture.md, «Tools для agents»): tool `reply`.

`answer` — у транзакції tool (`mcp/meet.py`). Порядок: номер `request` (не r- чи запиту немає — `absence`); рядок
запиту під `FOR UPDATE` — дві відповіді на той самий запит ідуть по черзі. Відповідає лише отримувач (`to_showcase`;
інший — `ownership`), лише на `pending` (інакше — `state`). `answer` — `yes` чи `no` (інше — `code`). `words` —
причина вільним текстом за бажанням: з нею обов'язкова `lang` (немає — `absence`, `lang`; невідомий код схема
відкидає `code`); текст іде через `human/member.py: take` (призначення `reason`, межа — лише Model Armor): не
пропустив — `rejection`, поле `words`, запит лишається `pending`, а рядок `human_text` і подія `text.screened`
(`rejected`) лишаються (tool фіксує транзакцію; на них спирається репутація, картка 55).

`yes` — стан `accepted`, `no` — `declined`; паузи після відмови немає (картка 73). Заповнює `answered_at` і
`answer_words` (h- причини, коли вона є); подія `request.answered`: showcase — отримувач; refs — r-, a- відправника,
h- причини (коли є); codes — `yes` чи `no`. Відповідь — `{"request", "state"}`, а для `accepted` ще `chat`.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.human import member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.meet.inbox import chat
from vitryny.meet.request import PENDING
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id

Connection = psycopg.Connection[tuple[object, ...]]

REQUEST = "request"
ANSWER = "answer"
WORDS = "words"
LANG = "lang"
YES = "yes"
NO = "no"
ANSWERS = (YES, NO)
STATES = {YES: "accepted", NO: "declined"}
PURPOSE = "reason"  # призначення тексту: `human/put.py: PURPOSES`


class Broken(Exception):
    """Рядок `request` не того виду: у базу писали повз `meet`. Текст без значень."""


def answer(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Відповідь вітрини `showcase` на запит у транзакції `tx`: `{"request", "state"}` (і `chat` для `accepted`) чи
    відмова з нашим полем."""
    try:
        number = Id("r", ids.parse("r", arguments.get(REQUEST)))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, REQUEST)
    row = tx.execute(
        "SELECT from_showcase, to_showcase, state FROM request WHERE id = %s FOR UPDATE", (number.value,)
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, REQUEST)
    sender, recipient, state = row
    if not isinstance(sender, str) or not isinstance(recipient, str) or not isinstance(state, str):
        raise Broken("reply: рядок request не того виду")
    if recipient != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, REQUEST)
    if state != PENDING:
        return Refusal(ErrorCode.STATE, REQUEST)
    said = arguments.get(ANSWER)
    if not isinstance(said, str) or said not in ANSWERS:
        return Refusal(ErrorCode.CODE, ANSWER)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    reason: Id | None = None
    if words is not None:
        if not isinstance(words, str):
            return Refusal(ErrorCode.TYPE, WORDS)
        if lang is None:
            return Refusal(ErrorCode.ABSENCE, LANG)
        if not isinstance(lang, str):
            return Refusal(ErrorCode.CODE, LANG)
        taken = member.take(tx, showcase, words, lang, PURPOSE, WORDS)
        if isinstance(taken, Refusal):
            return taken
        reason = taken
    new_state = STATES[said]
    tx.execute(
        "UPDATE request SET state = %s, answered_at = %s, answer_words = %s WHERE id = %s",
        (new_state, datetime.now(UTC), None if reason is None else reason.value, number.value),
    )
    append(
        tx,
        EventType.REQUEST_ANSWERED,
        showcase=showcase,
        refs=(number, Id("a", sender), *(() if reason is None else (reason,))),
        codes=(Code(said),),
    )
    record: dict[str, Value] = {"request": number, "state": Code(new_state)}
    if said == YES:
        record["chat"] = chat(number)
    return record
