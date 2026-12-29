"""Підсумок знайомства (картка 54; Docs/architecture.md, «Tools для agents», «Як рахується репутація»): tool `confirm`.

`confirmed` — у транзакції tool (`mcp/meet.py`). Порядок: номер `request` (не r- — `absence`); `met` — `yes` чи `no`
(інше — `code`, як `answer` у `reply`); `like` — `true` чи `false` (типово `false`; не так і не ні чи `true` з `no` —
`type`); рядок запиту під `FOR UPDATE` (немає — `absence`) — два підтвердження того самого запиту йдуть по черзі, і
друге бачить перше. Підтверджує лише сторона запиту (`ownership`); ця сторона вже підтверджувала — `repetition`;
запит не `accepted` — `state`. `words` — за бажанням, як пройшло знайомство, вільним текстом; з ним обов'язкова
`lang` (немає — `absence`, `lang`; невідомий код схема відкидає `code`); текст іде через `human/member.py: take`
(призначення `reason`, межа — лише Model Armor, `ARMOR_MAX_CHARS`): не пропустив — `rejection`, поле `words`,
підтвердження немає, а рядок `human_text` і подія `text.screened` (`rejected`) лишаються (tool фіксує транзакцію).

Підтвердження — рядок `confirmation` і подія `request.confirmed`: showcase — та, що підтверджує; refs — r-, h- підсумку
(коли є); codes — `yes` чи `no`; nums — `liked` 0 чи 1. Коли підтвердила й друга сторона: обидві `yes` — стан запиту
`confirmed`, подія `acquaintance.confirmed` (refs — a- відправника, a- отримувача, r-) і на кожен лайк
`acquaintance.liked` (a- того, хто вподобав, a- кого, r-) у тій самій транзакції — з них рахуватиме репутація
(картка 55, `REP_HANDSHAKE` і `REP_LIKE`); інакше — стан `closed`, ребра немає. Правило ребра — слово власника
2026-12-28 («якщо там вони хлопнули по руках, то по одному очку довіри їм нарахувати», відповідь «обидві сторони» на
https://trello.com/c/3Pw0yRXD). Відповідь — `{"request", "state"}`: `accepted`, поки друга сторона мовчить, тоді
`confirmed` чи `closed`. Чат (картка 53) лишається відкритим у всіх трьох станах (`meet/chat.py: OPEN`).

Підсумок і лайк другої сторони бачить лише ця сторона й лише після обох підтверджень (`meet/inbox.py: outcome`) —
щоб ніхто не підлаштовував свою відповідь під чужу.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.human import member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num

Connection = psycopg.Connection[tuple[object, ...]]

REQUEST = "request"
MET = "met"
LIKE = "like"
WORDS = "words"
LANG = "lang"
YES = "yes"
NO = "no"
ANSWERS = (YES, NO)
ACCEPTED = "accepted"  # стан запиту, який можна підтверджувати (`meet/reply.py: STATES`)
CONFIRMED = "confirmed"
CLOSED = "closed"
PURPOSE = "reason"  # призначення тексту: `human/put.py: PURPOSES`


class Broken(Exception):
    """Рядок `request` чи `confirmation` не того виду: у базу писали повз `meet`. Текст без значень."""


def confirmed(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Підтвердження вітрини `showcase` у транзакції `tx`: `{"request", "state"}` чи відмова з нашим полем."""
    try:
        number = Id("r", ids.parse("r", arguments.get(REQUEST)))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, REQUEST)
    said = arguments.get(MET)
    if not isinstance(said, str) or said not in ANSWERS:
        return Refusal(ErrorCode.CODE, MET)
    like = arguments.get(LIKE, False)
    if not isinstance(like, bool) or (like and said != YES):
        return Refusal(ErrorCode.TYPE, LIKE)
    row = tx.execute(
        "SELECT from_showcase, to_showcase, state FROM request WHERE id = %s FOR UPDATE", (number.value,)
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, REQUEST)
    sender, recipient, state = row
    if not isinstance(sender, str) or not isinstance(recipient, str) or not isinstance(state, str):
        raise Broken("confirm: рядок request не того виду")
    if showcase.value not in (sender, recipient):
        return Refusal(ErrorCode.OWNERSHIP, REQUEST)
    rows = tx.execute("SELECT showcase, met, liked FROM confirmation WHERE request = %s", (number.value,)).fetchall()
    others: dict[str, tuple[bool, bool]] = {}
    for side, met, liked in rows:
        if not isinstance(side, str) or not isinstance(met, bool) or not isinstance(liked, bool):
            raise Broken("confirm: рядок confirmation не того виду")
        others[side] = (met, liked)
    if showcase.value in others:
        return Refusal(ErrorCode.REPETITION, REQUEST)
    if state != ACCEPTED:
        return Refusal(ErrorCode.STATE, REQUEST)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    outcome: Id | None = None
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
        outcome = taken
    tx.execute(
        "INSERT INTO confirmation (request, showcase, met, words, liked, at) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            number.value,
            showcase.value,
            said == YES,
            None if outcome is None else outcome.value,
            like,
            datetime.now(UTC),
        ),
    )
    append(
        tx,
        EventType.REQUEST_CONFIRMED,
        showcase=showcase,
        refs=(number, *(() if outcome is None else (outcome,))),
        codes=(Code(said),),
        nums={"liked": Num(int(like), 0, 1)},
    )
    other = recipient if showcase.value == sender else sender
    if other not in others:
        return {"request": number, "state": Code(ACCEPTED)}
    other_met, other_liked = others[other]
    if not (said == YES and other_met):
        tx.execute("UPDATE request SET state = %s WHERE id = %s", (CLOSED, number.value))
        return {"request": number, "state": Code(CLOSED)}
    tx.execute("UPDATE request SET state = %s WHERE id = %s", (CONFIRMED, number.value))
    append(tx, EventType.ACQUAINTANCE_CONFIRMED, refs=(Id("a", sender), Id("a", recipient), number))
    likes = {showcase.value: like, other: other_liked}
    for liker, liked_other in ((sender, recipient), (recipient, sender)):
        if likes[liker]:
            append(tx, EventType.ACQUAINTANCE_LIKED, refs=(Id("a", liker), Id("a", liked_other), number))
    return {"request": number, "state": Code(CONFIRMED)}
