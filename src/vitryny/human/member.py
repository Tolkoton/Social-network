"""Текст учасника для agents (картка 01b): прийняти (`take`) і скласти `MemberText` (`member_text`).

`take` — вхід для tools, що приймають текст (`card_publish`, `idea_add`, `idea_argue`, `request`, `reply`,
`confirm`): `put_text` у транзакції tool; відмови `length` і `format` — з полем tool, `rejected` Model Armor —
`Refusal(rejection, поле)`. Рядок `human_text` і подія `text.screened` лишаються в `tx` і при відмові `rejection`:
tool, що відкрив транзакцію, фіксує її, а не відкочує (`Refusal` повертається, не кидається) — на подію спирається
репутація (картка 55).

`member_text` — єдине місце, де складається `MemberText` (canary шукає інші виклики, `ops/canary.py`): лише рядок
`human_text` `accepted`, вид `text`, мова є, текст з оригіналів (`human.read.read`) проходить `base/plain.py: fault`.
Інакше — `Unreadable`. З `chars` — лише підсумок, перші слова тексту з «…» (`search`, картка 42).
"""

import psycopg

from vitryny.base import plain
from vitryny.human.put import ACCEPTED, KIND, put_text
from vitryny.human.read import Unreadable, read
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, MemberText

Connection = psycopg.Connection[tuple[object, ...]]

# `Unreadable` — і для `ops` (замок 3 не пускає їх до `human.read`).
__all__ = ["Unreadable", "member_text", "take"]

_FIELD_REFUSALS = frozenset({ErrorCode.LENGTH, ErrorCode.FORMAT})


def take(tx: Connection, showcase: Id, text: str, lang: str | None, purpose: str, field: str) -> Id | Refusal:
    """Текст вітрини `showcase` до agents: номер `h-` (`accepted`) чи відмова з полем `field` tool.

    `length` (понад межу Model Armor, `settings/start.py: ARMOR_MAX_CHARS`), `format` — `Refusal(код, field)`; мова — `Refusal(code, lang)`; `rejected` — `Refusal(rejection,
    field)`, рядок і подія в `tx`; збій Google — `Refusal(fault)`.
    """
    result = put_text(tx, showcase, text, lang, purpose)
    if isinstance(result, Refusal):
        return Refusal(result.code, field) if result.code in _FIELD_REFUSALS else result
    if result.state != ACCEPTED:
        return Refusal(ErrorCode.REJECTION, field)
    return result.id


ELLIPSIS = "…"


def summary(text: str, chars: int) -> str:
    """Перші слова тексту до `chars` знаків разом із «…» (картка 42, видача як у Google): текст, що вміщається, — як
    є; довший — обрізаний по останньому пробілу в межі (слово без пробілу — по знаку) і з «…»."""
    if len(text) <= chars:
        return text
    head = text[: chars - len(ELLIPSIS)]
    cut = head.rstrip()
    space = max(cut.rfind(" "), cut.rfind("\n"), cut.rfind("\t"))
    if space > 0 and not text[len(head)].isspace():
        cut = cut[:space]
    return cut.rstrip() + ELLIPSIS


def member_text(tx: Connection, h: Id, chars: int | None = None) -> MemberText:
    """`MemberText` тексту `h-`: автор — вітрина рядка, мова — з рядка. Не той рядок чи текст — `Unreadable`.
    `chars` — лише підсумок: перші слова до `chars` знаків з «…» (`summary`; `search`, картка 42).

    Збій Cloud Storage — `storage.StorageFailed`.
    """
    if h.kind != "h":
        raise Unreadable("не номер h-")
    row = tx.execute("SELECT showcase, kind, state, lang FROM human_text WHERE id = %s", (h.value,)).fetchone()
    if row is None:
        raise Unreadable("тексту немає")
    showcase, kind, state, lang = row
    if kind != KIND or state != ACCEPTED or not isinstance(lang, str) or not isinstance(showcase, str):
        raise Unreadable("текст не accepted, без мови чи без вітрини")
    try:
        author = Id("a", showcase)
        language = Code(lang)
    except ValueError:
        raise Unreadable("вітрина чи мова рядка не того виду") from None
    text = read(tx, h.value)
    if not text.strip() or plain.fault(text) is not None:
        raise Unreadable("текст не простий")
    if chars is not None:
        text = summary(text, chars)
    return MemberText(text, language, author)
