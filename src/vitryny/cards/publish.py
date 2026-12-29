"""Публікація картки текстом людини (картка 39; Docs/architecture.md, «З чого складається картка»; Docs/flow.md,
«Вітрина: від розмови до картки»).

`screen` і `add` — дві транзакції `card_publish` (`mcp/cards.py`), між ними — вектор (`cards/index.py`): виклики
Google не йдуть під замком журналу, який бере `text.screened`. `screen`: спершу — вид (код групи `kinds`; `custom` — `code`, `kind`, доки
власних вітрин немає, картка 46), мови (коди групи `langs`, щонайменше одна, без повторів), країна (код групи
`countries`, за бажанням) і строк (один із `settings/start.py: CARD_TERMS`, інакше `range`, `term`). Ці відмови —
до тексту, нічого не пишуть. Тоді текст через `human/member.py: take` з призначенням `card` (межа — лише Model Armor,
`ARMOR_MAX_CHARS`; посилання чи розмітка — `format`, `words`; невідома мова тексту — `code`, `lang`). Відмова Model
Armor лишає рядок `human_text` і подію `text.screened` (tool фіксує транзакцію), картки немає; збій Model Armor чи
Cloud Storage — `fault`, нічого не створено.

`add` (картка 41) кладе об'єкт картки в колекцію її виду й рахує `similar` (`cards/index.py`), тоді пише картку. Збій
Agent Retrieval чи моделі векторів — `fault`: картки немає, а слова стирає `drop` (стан `erased`, подія `text.erased`).

Картка — рядок `card` у стані `active`, `expires_at` = зараз + `term` днів, і подія `card.published`: showcase; refs —
c-, k-, h-; codes — вид, мова тексту, мови, країна (коли є) — у такому порядку; nums — `term` і `langs` (скільки мов),
за ними replay розрізняє мову тексту, мови й країну. Після неї — збіги з постійними запитами (картка 43,
`search/standing.py`: пошук у колекції — разом із `similar`, до рядка картки; події `match.found` — після
`card.published`). Тексту ні в журналі, ні у відповіді немає. Відповідь — номер,
стан, `similar` (скільки карток знайшов би пошук із цією карткою зараз), `page` — адреса сторінки картки на
відкритому сайті (`cards/address.py`, картка 65; порожнє `SITE_URL` — поля немає) і речення для людини `card.public`:
картка відкрита всім.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from vitryny import vocab
from vitryny.base import ids
from vitryny.cards import address, index
from vitryny.human import erase, member
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Id, Num
from vitryny.search import standing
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
SIMILAR_HI = 2**31 - 1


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


@dataclass(frozen=True)
class Screened:
    """Картка, чий текст Model Armor пропустив: усе для рядка `card`; слова — лише до вектора й об'єкта колекції."""

    kind: Code
    langs: list[Code]
    country: Code | None
    term: int
    taken: Id
    lang: str
    words: str


def screen(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Screened | Refusal:
    """Перша транзакція `card_publish`: вид, мови, країна, строк, тоді текст через Model Armor; відмова — з полем."""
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
    return Screened(kind, langs, country, term, taken, lang, words)


def add(tx: Connection, showcase: Id, client: Id, screened: Screened, vector: list[float]) -> Value:
    """Друга транзакція `card_publish`: об'єкт картки в колекції її виду, `similar` і постійні запити, до яких вона
    близька, тоді рядок `card`, подія `card.published` і збіги `match.found` — замок журналу береться вже після
    викликів Google. Збій Google — `RetrievalFailed`
    (транзакцію відкочує той, хто її відкрив, а слова стирає `drop`; об'єкт, що лишився в колекції, `similar` інших
    карток відкине: номера в базі немає)."""
    card = Id("c", ids.new("c"))
    langs = [code.value for code in screened.langs]
    country = None if screened.country is None else screened.country.value
    index.index(card, screened.kind.value, langs, country, screened.words, vector)
    near = index.similar(tx, showcase, card, screened.kind.value, langs, vector)
    waiting = standing.near(screened.kind.value, vector)
    created = datetime.now(UTC)
    tx.execute(
        "INSERT INTO card (id, showcase, kind, words, lang, langs, country, term, created_at, expires_at, state)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            card.value,
            showcase.value,
            screened.kind.value,
            screened.taken.value,
            screened.lang,
            langs,
            country,
            screened.term,
            created,
            created + timedelta(days=screened.term),
            ACTIVE,
        ),
    )
    append(
        tx,
        EventType.CARD_PUBLISHED,
        showcase=showcase,
        refs=(card, client, screened.taken),
        codes=(
            screened.kind,
            Code(screened.lang),
            *screened.langs,
            *(() if screened.country is None else (screened.country,)),
        ),
        nums={"term": Num(screened.term, 1, max(CARD_TERMS)), "langs": Num(len(langs), 1, LANGS_HI)},
    )
    standing.check(tx, showcase, card, langs, waiting)
    page = address.page(card)
    return {
        "card": card,
        "state": Code(ACTIVE),
        "similar": Num(near, 0, SIMILAR_HI),
        **({} if page is None else {"page": page}),
        "notice": Fixed("card.public"),
    }


def drop(tx: Connection, screened: Screened) -> None:
    """Після збою Google між транзакціями чи в другій: картки немає, слова стерто з оригіналів (`human/erase.py`:
    стан `erased`, подія `text.erased`). Не вдалося стерти (Cloud Storage) — рядок лишається `accepted` без картки."""
    erase.erase(tx, screened.taken.value)
