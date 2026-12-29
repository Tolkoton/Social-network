"""Вхідні й вихідні запити на знайомство (картка 52; Docs/architecture.md, «Tools для agents»): tool `inbox`.

`listed` — `{"requests": [...]}`: до `INBOX_NEWEST` найновіших запитів вітрини в бік `direction` (`in` — їй, `out` —
від неї). Кожен — `request` (r-), `card` (c- цієї вітрини в запиті), `other` (c- іншої сторони), `member_text` (текст
запиту мовою автора, автор — відправник), `state`; для `accepted`, `confirmed` і `closed` ще `chat` — `Link` на
`/chat/r-…` (картка 53; `meet/chat.py: OPEN`); коли отримувач відповів із текстом — ще `reply`: `{"member_text": …}`
(автор — отримувач). Коли обидві сторони підтвердили знайомство (`confirmed` чи `closed`, картка 54) — ще `outcome`
підтвердження другої сторони: `met` (`yes` чи `no`), `liked` (чи вподобала цю сторону) і, коли вона написала підсумок,
`member_text` (автор — друга сторона). Раніше — нічого: свою відповідь ніхто не підлаштовує під чужу. Текст складає
лише `human/member.py: member_text`; не читається (`Unreadable`, стертий) — без поля. Новачків, рівнів репутації й
строку запиту немає (картка 73), тож і полів про них немає.
"""

import psycopg

from vitryny.human import member
from vitryny.human.storage import StorageFailed
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Flag, Id, Link
from vitryny.settings.start import INBOX_NEWEST

Connection = psycopg.Connection[tuple[object, ...]]

DIRECTION = "direction"
IN = "in"
OUT = "out"
DIRECTIONS = (IN, OUT)
OPEN = ("accepted", "confirmed", "closed")  # стани, у яких є чат (`meet/chat.py: OPEN`; `meet` не імпортує `pages`)
DONE = ("confirmed", "closed")  # обидві сторони підтвердили (`meet/confirm.py`)
CHAT_PREFIX = "/chat/"  # сторінка чату запиту (картка 53): `/chat/r-…`


class Broken(Exception):
    """Рядок `request` не того виду: у базу писали повз `meet`. Текст без значень."""


def chat(number: Id) -> Link:
    """Посилання на чат запиту `number` (картка 53 дасть саму сторінку під passkey)."""
    return Link(CHAT_PREFIX + number.value)


def _text(tx: Connection, words: object) -> Value | None:
    """`MemberText` тексту `words` (h-) чи None, коли його вже не прочитати."""
    if not isinstance(words, str):
        return None
    try:
        return member.member_text(tx, Id("h", words))
    except member.Unreadable:
        return None


def _outcome(tx: Connection, request: Id, showcase: Id) -> Value | None:
    """Підтвердження другої сторони запиту `request` (не `showcase`): `met`, `liked` і `member_text` підсумку, коли
    він є й читається. Немає підтвердження — None."""
    row = tx.execute(
        "SELECT met, liked, words FROM confirmation WHERE request = %s AND showcase <> %s",
        (request.value, showcase.value),
    ).fetchone()
    if row is None:
        return None
    met, liked, words = row
    if not isinstance(met, bool) or not isinstance(liked, bool):
        raise Broken("inbox: рядок confirmation не того виду")
    found: dict[str, Value] = {"met": Code("yes" if met else "no"), "liked": Flag(liked)}
    text = _text(tx, words)
    if text is not None:
        found["member_text"] = text
    return found


def listed(tx: Connection, showcase: Id, direction: str) -> Value | Refusal:
    """Відповідь `inbox` для вітрини `showcase` в бік `direction`. Невідомий бік — `code`; збій Cloud Storage —
    `fault`."""
    if direction not in DIRECTIONS:
        return Refusal(ErrorCode.CODE, DIRECTION)
    mine, card, other = (
        ("to_showcase", "to_card", "from_card") if direction == IN else ("from_showcase", "from_card", "to_card")
    )
    rows = tx.execute(
        f"SELECT id, {card}, {other}, words, state, answer_words FROM request WHERE {mine} = %s"
        " ORDER BY created_at DESC, id DESC LIMIT %s",
        (showcase.value, INBOX_NEWEST),
    ).fetchall()
    found: list[Value] = []
    for number, my_card, other_card, words, state, answer_words in rows:
        if not all(isinstance(part, str) for part in (number, my_card, other_card, state)):
            raise Broken("inbox: рядок request не того виду")
        request = Id("r", str(number))
        item: dict[str, Value] = {"request": request, "card": Id("c", str(my_card)), "other": Id("c", str(other_card))}
        try:
            text = _text(tx, words)
            answer = _text(tx, answer_words)
            outcome = _outcome(tx, request, showcase) if state in DONE else None
        except StorageFailed:
            return Refusal(ErrorCode.FAULT)
        if text is not None:
            item["member_text"] = text
        item["state"] = Code(str(state))
        if state in OPEN:
            item["chat"] = chat(request)
        if answer is not None:
            item["reply"] = {"member_text": answer}
        if outcome is not None:
            item["outcome"] = outcome
        found.append(item)
    return {"requests": tuple(found)}
