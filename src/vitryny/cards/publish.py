"""Публікація картки текстом людини (картка 39; Docs/architecture.md, «З чого складається картка»; Docs/flow.md,
«Вітрина: від розмови до картки»).

`publish` — `card_publish` в одній транзакції tool. Спершу — вид (код групи `kinds`; `custom` — `code`, `kind`, доки
власних вітрин немає, картка 46), мови (коди групи `langs`, щонайменше одна, без повторів), країна (код групи
`countries`, за бажанням) і строк (один із `settings/start.py: CARD_TERMS`, інакше `range`, `term`). Ці відмови —
до тексту, нічого не пишуть. Тоді текст через `human/member.py: take` з призначенням `card` (межа — лише Model Armor,
`ARMOR_MAX_CHARS`; посилання чи розмітка — `format`, `words`; невідома мова тексту — `code`, `lang`). Відмова Model
Armor лишає рядок `human_text` і подію `text.screened` (tool фіксує транзакцію), картки немає; збій Google — `fault`,
нічого не створено.

Картка — рядок `card` у стані `active`, `expires_at` = зараз + `term` днів, і подія `card.published`: showcase; refs —
c-, k-, h-; codes — вид, мова тексту, мови, країна (коли є) — у такому порядку; nums — `term` і `langs` (скільки мов),
за ними replay розрізняє мову тексту, мови й країну. Тексту ні в журналі, ні у відповіді немає. Відповідь — номер,
стан і речення для людини `card.public`: картка відкрита всім.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import psycopg

from vitryny import vocab
from vitryny.base import ids
from vitryny.human import member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Id, Num
from vitryny.settings.start import CARD_TERMS

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"
WITHDRAWN = "withdrawn"
PURPOSE = "card"  # призначення тексту: `human/put.py: PURPOSES`
CUSTOM = "custom"  # вид власної вітрини: тип пише людина текстом, дасть картка 46
KINDS, LANGS, COUNTRIES = "kinds", "langs", "countries"  # групи словника

KIND = "kind"
WORDS = "words"
LANG = "lang"
LANGS_FIELD = "langs"
COUNTRY = "country"
TERM = "term"
LANGS_HI = 2**31 - 1


def _codes(tx: Connection, arguments: Mapping[str, object]) -> tuple[Code, list[Code], Code | None] | Refusal:
    """Вид, мови й країна з аргументів — коди словника; інакше `Refusal(code, поле)` (порожні мови — `range`)."""
    try:
        kind = vocab.code(tx, arguments.get(KIND), KIND, KINDS)
        if kind.value == CUSTOM:
            return Refusal(ErrorCode.CODE, KIND)
        raw = arguments.get(LANGS_FIELD)
        if not isinstance(raw, list):
            return Refusal(ErrorCode.TYPE, LANGS_FIELD)
        if not raw:
            return Refusal(ErrorCode.RANGE, LANGS_FIELD)
        if len(set(map(str, raw))) != len(raw):
            return Refusal(ErrorCode.CODE, LANGS_FIELD)
        langs = [vocab.code(tx, item, LANGS_FIELD, LANGS) for item in raw]
        given = arguments.get(COUNTRY)
        country = None if given is None else vocab.code(tx, given, COUNTRY, COUNTRIES)
    except vocab.Refused as refused:
        return refused.refusal
    return kind, langs, country


def publish(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Картка вітрини `showcase` у транзакції `tx`: `{"card": c-, "state": active, "notice": …}` чи відмова з полем."""
    codes = _codes(tx, arguments)
    if isinstance(codes, Refusal):
        return codes
    kind, langs, country = codes
    term = arguments.get(TERM)
    if isinstance(term, bool) or not isinstance(term, int):
        return Refusal(ErrorCode.TYPE, TERM)
    if term not in CARD_TERMS:
        return Refusal(ErrorCode.RANGE, TERM)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    if not isinstance(words, str):
        return Refusal(ErrorCode.TYPE, WORDS)
    if not isinstance(lang, str):
        return Refusal(ErrorCode.CODE, LANG)
    taken = member.take(tx, showcase, words, lang, PURPOSE, WORDS)
    if isinstance(taken, Refusal):
        return taken
    card = Id("c", ids.new("c"))
    created = datetime.now(UTC)
    tx.execute(
        "INSERT INTO card (id, showcase, kind, words, lang, langs, country, term, created_at, expires_at, state)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            card.value,
            showcase.value,
            kind.value,
            taken.value,
            lang,
            [code.value for code in langs],
            None if country is None else country.value,
            term,
            created,
            created + timedelta(days=term),
            ACTIVE,
        ),
    )
    append(
        tx,
        EventType.CARD_PUBLISHED,
        showcase=showcase,
        refs=(card, client, taken),
        codes=(kind, Code(lang), *langs, *(() if country is None else (country,))),
        nums={"term": Num(term, 1, max(CARD_TERMS)), "langs": Num(len(langs), 1, LANGS_HI)},
    )
    return {"card": card, "state": Code(ACTIVE), "notice": Fixed("card.public")}
