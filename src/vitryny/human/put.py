"""Слова людини на вході (замки 2 і 3): карантин → Model Armor → оригінали або стерто.

Призначення (`purpose`) — одне з `PURPOSES` (текст для agents у `member_text`, картка 01b) або `words` (слова людей
для людей, чат картки 53: мови немає, `fault` не кличеться). Межа знаків одна — найбільший текст, який перевіряє
Model Armor (`settings/start.py: ARMOR_MAX_CHARS`, картка 73); своїх меж немає.

Порядок: межа Model Armor, `base/plain.py: fault` (посилання, розмітка, керівні знаки — `format`), мова (код групи
`langs`), номер `h-`, об'єкт `text/h-….txt` у карантині, `guard.screen_text`; пройшло — копія в
оригінали й стерто з карантину (`accepted`), ні — стерто з карантину (`rejected`). Далі рядок `human_text` і подія
`text.screened` — у транзакції `tx`. Виклики Google йдуть раніше за будь-який запис у `tx`, тож lock журналу
(його бере `append` останнім) на час Google не тримається. Тексту немає ні в базі, ні в журналі: лише назва
об'єкта, мова й коди фільтрів.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny import vocab
from vitryny.base import ids, plain
from vitryny.guard.armor import ArmorFailed, screen_text
from vitryny.human import storage
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id
from vitryny.settings.start import ARMOR_MAX_CHARS

Connection = psycopg.Connection[tuple[object, ...]]

KIND = "text"
ACCEPTED = "accepted"
REJECTED = "rejected"
FIELD = "words"
WORDS = "words"  # призначення: слова людей для людей (чат)
LANG_FIELD = "lang"
LANGS = "langs"  # група словника з кодами мов
# Призначення тексту до agents: вітрина, ідея, аргумент `idea_argue`, причина `reply` і `confirm`, повідомлення запиту.
PURPOSES = ("card", "idea", "argument", "reason", "request")


@dataclass(frozen=True)
class Put:
    """Номер `h-` і стан: `accepted` (лежить в оригіналах) чи `rejected` (стерто)."""

    id: Id
    state: str


def object_name(h: Id) -> str:
    """Назва об'єкта тексту в бакеті: `text/h-….txt`."""
    return f"{KIND}/{h.value}.txt"


def put_text(tx: Connection, showcase: Id, text: str, lang: str | None, purpose: str) -> Put | Refusal:
    """Слова людини вітрини `showcase` з призначенням `purpose` (одне з `PURPOSES` або `words`).

    Понад `ARMOR_MAX_CHARS` знаків — `Refusal(length, words)`; для тексту до agents: посилання, розмітка чи керівний знак —
    `Refusal(format, words)`, мова — не код групи `langs` — `Refusal(code, lang)`. У всіх трьох нічого не створено
    і до Google не звертались. Для `words` мова — None. Невідоме призначення — ValueError без значення.

    Збій Model Armor чи Cloud Storage — `Refusal(fault)`: рядка й події немає, об'єкти цього `h-` стерто в обох
    бакетах. Збій бази — так само стерто, а помилка psycopg іде далі (транзакцію відкотить той, хто її відкрив).
    """
    if purpose != WORDS and purpose not in PURPOSES:
        raise ValueError("put_text: невідоме призначення")
    if not isinstance(text, str) or len(text) > ARMOR_MAX_CHARS:
        return Refusal(ErrorCode.LENGTH, FIELD)
    language: Code | None = None
    if purpose != WORDS:
        if plain.fault(text) is not None:
            return Refusal(ErrorCode.FORMAT, FIELD)
        try:
            language = vocab.code(tx, lang, LANG_FIELD, LANGS)
        except vocab.Refused as refused:
            return refused.refusal
    h = Id("h", ids.new("h"))
    name = object_name(h)
    try:
        where = storage.buckets()
        storage.put(where.quarantine, name, text.encode("utf-8"), storage.TEXT_TYPE)
        verdict = screen_text(text)
        if verdict.passed:
            storage.copy(where.quarantine, name, where.originals)
        storage.delete(where.quarantine, name)
    except (storage.StorageFailed, ArmorFailed):
        _erase_objects(name)
        return Refusal(ErrorCode.FAULT, None)
    state = ACCEPTED if verdict.passed else REJECTED
    filters = [Code(code) for code in verdict.filters]
    try:
        at = datetime.now(UTC)
        tx.execute(
            "INSERT INTO human_text (id, showcase, kind, object, verdict, state, at, lang)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                h.value,
                showcase.value,
                KIND,
                name,
                [code.value for code in filters],
                state,
                at,
                None if language is None else language.value,
            ),
        )
        # codes: вид, призначення, мова (коли є), стан, фільтри — порядок сталий (log/types.py).
        head = (Code(KIND), Code(purpose), *(() if language is None else (language,)), Code(state))
        append(tx, EventType.TEXT_SCREENED, showcase=showcase, refs=(h,), codes=(*head, *filters))
    except BaseException:
        _erase_objects(name)
        raise
    return Put(h, state)


def _erase_objects(name: str) -> None:
    """Стерти об'єкт з обох бакетів; що не вдалося — лишається (карантин стирає сам за добу)."""
    try:
        where = storage.buckets()
    except storage.StorageFailed:
        return
    for bucket in (where.quarantine, where.originals):
        try:
            storage.delete(bucket, name)
        except storage.StorageFailed:
            continue
