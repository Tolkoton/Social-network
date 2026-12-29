"""Чат двох людей прийнятого запиту (картка 53; Docs/architecture.md, «Що відкриває token, а що passkey»): сторінка
`/chat/r-…` під passkey (`pages/chat.py`). Agents сюди не ходять: жодна tool цього модуля не імпортує
(.importlinter), `inbox` дає лише посилання `chat`.

`opened` — номер запиту й сторона: запиту немає — `absence`; вітрина сесії не одна з двох сторін — `ownership`;
запит не в `OPEN` (`accepted`, а після підсумку знайомства — `confirmed` чи `closed`, картка 54) — `state`. Із
`OPEN` запит не виходить (`meet/reply.py` пише лише з `pending`, `meet/confirm.py` — з `accepted` у `confirmed` чи
`closed`), тож перевірка до Model Armor лишається правдою й після.

`post` — слова людини в транзакції `tx`: `human/put.py: put_text` з призначенням `words` (без мови й без `fault`:
слова людей для людей, `member_text` з них не складається; межа — лише Model Armor, `ARMOR_MAX_CHARS`, інакше
`length`); Model Armor не пропустив — `rejection`, повідомлення немає, а рядок `human_text` і подія
`text.screened` (`rejected`) лишаються (сторінка фіксує транзакцію, як tools із `take`). Пропустив — рядок
`chat_message` і подія `chat.posted` (showcase — автор; refs — r-, h-).

`messages` — повідомлення запиту від старших до новіших: автор, h- і час сервера. Самих слів тут немає: їх читає
лише `pages` через `human.read` (замок 3).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.human.put import ACCEPTED as TEXT_ACCEPTED
from vitryny.human.put import WORDS, put_text
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id

Connection = psycopg.Connection[tuple[object, ...]]

# стани запиту, у яких є чат: `accepted` (`meet/reply.py: STATES`), `confirmed` і `closed` (`meet/confirm.py`)
OPEN = ("accepted", "confirmed", "closed")
FIELD = "text"  # поле форми з текстом повідомлення


class Broken(Exception):
    """Рядок `request` чи `chat_message` не того виду: у базу писали повз `meet`. Текст без значень."""


@dataclass(frozen=True)
class Message:
    """Повідомлення чату: автор (a-…), h- слів і час сервера."""

    showcase: str
    words: str
    at: datetime


def number(value: str) -> Id | None:
    """Номер запиту з адреси `/chat/r-…`; не номер r- — None (значення далі не йде)."""
    try:
        return Id("r", ids.parse("r", value))
    except ValueError:
        return None


def opened(tx: Connection, showcase: str, request: Id) -> Refusal | None:
    """Чи може вітрина `showcase` бачити й писати в чаті `request`: None — так; інакше `absence`, `ownership` чи
    `state` (поле `request`)."""
    row = tx.execute(
        "SELECT from_showcase, to_showcase, state FROM request WHERE id = %s", (request.value,)
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, "request")
    sender, recipient, state = row
    if not isinstance(sender, str) or not isinstance(recipient, str) or not isinstance(state, str):
        raise Broken("chat: рядок request не того виду")
    if showcase not in (sender, recipient):
        return Refusal(ErrorCode.OWNERSHIP, "request")
    if state not in OPEN:
        return Refusal(ErrorCode.STATE, "request")
    return None


def messages(tx: Connection, request: Id) -> list[Message]:
    """Повідомлення чату `request` від старших до новіших."""
    rows = tx.execute(
        "SELECT showcase, human_text, at FROM chat_message WHERE request = %s ORDER BY id", (request.value,)
    ).fetchall()
    found: list[Message] = []
    for showcase, words, at in rows:
        if not isinstance(showcase, str) or not isinstance(words, str) or not isinstance(at, datetime):
            raise Broken("chat: рядок chat_message не того виду")
        found.append(Message(showcase, words, at))
    return found


def post(tx: Connection, showcase: Id, request: Id, text: str) -> Id | Refusal:
    """Повідомлення вітрини `showcase` у чаті `request` (сторону й стан уже перевірив `opened`): номер h- чи
    відмова `length`, `rejection` (поле `text`) або `fault`."""
    put = put_text(tx, showcase, text, None, WORDS)
    if isinstance(put, Refusal):
        return Refusal(put.code, FIELD) if put.code == ErrorCode.LENGTH else put
    if put.state != TEXT_ACCEPTED:
        return Refusal(ErrorCode.REJECTION, FIELD)
    tx.execute(
        "INSERT INTO chat_message (request, showcase, human_text, at) VALUES (%s, %s, %s, %s)",
        (request.value, showcase.value, put.id.value, datetime.now(UTC)),
    )
    append(tx, EventType.CHAT_POSTED, showcase=showcase, refs=(request, put.id))
    return put.id
