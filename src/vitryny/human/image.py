"""Малюнок людини на картці (картка 44; Docs/architecture.md, «Файли в Cloud Storage» і «П'ять замків»): карантин →
Model Armor → оригінали або стерто.

`put_image(tx, card, data, via)` — і для PUT на одноразову адресу `/u/…` (`cards/upload.py`, `via` — програма k-…),
і для форми сторінки `/v/…` (`pages/view.py`, `via` None). Порядок: межа Model Armor (`settings/start.py:
ARMOR_MAX_IMAGE_BYTES`; більший файл Model Armor пропускає без перевірки — `size`), формат за першими байтами (JPEG,
PNG, BMP — `guard/armor.py: IMAGE_TYPES`; інше чи порожній файл — `format`), номер `h-`, об'єкт `image/h-….РОЗШ` у
карантині, `guard.screen_image`; пройшло — копія в оригінали й стерто з карантину (`accepted`), ні — стерто з
карантину (`rejected`, відмова `rejection`). Далі рядок `human_text` kind image з карткою і подія `upload.used` — у
транзакції `tx`. Виклики Google йдуть раніше за будь-який запис у журнал (lock журналу бере `append` останнім).
Кількість малюнків на картці не обмежена (власник 2026-12-28, картка 73).

Кожен виклик пише рівно одну подію `upload.used` (refs c-, k- коли є, h- коли є рядок; codes — підсумок). Малюнок не
йде ні в `member_text`, ні в жодну відповідь MCP: його бачать лише люди на `/v/…` (`human/read.py: read_image`).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.guard.armor import IMAGE_TYPES, ArmorFailed, screen_image
from vitryny.human import storage
from vitryny.human.put import ACCEPTED, REJECTED
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id
from vitryny.settings.start import ARMOR_MAX_IMAGE_BYTES

Connection = psycopg.Connection[tuple[object, ...]]

KIND = "image"
FIELD = "picture"
FAULT = "fault"
# Розширення об'єкта за форматом: з нього `read_image` знає тип, не відкриваючи файл.
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/bmp": "bmp"}
TYPES = {extension: mime for mime, extension in EXTENSIONS.items()}


@dataclass(frozen=True)
class Target:
    """Картка, до якої додають малюнок, і її власник (вітрина a-)."""

    card: Id
    showcase: Id


@dataclass(frozen=True)
class Put:
    """Номер `h-` і стан: `accepted` (лежить в оригіналах) чи `rejected` (стерто)."""

    id: Id
    state: str


def kind_of(data: bytes) -> str | None:
    """Формат за першими байтами: mime з `IMAGE_TYPES` чи None."""
    return next((mime for mime, head in IMAGE_TYPES.items() if data.startswith(head)), None)


def object_name(h: Id, mime: str) -> str:
    """Назва об'єкта малюнка в бакеті: `image/h-….jpg|png|bmp`."""
    return f"{KIND}/{h.value}.{EXTENSIONS[mime]}"


def used(tx: Connection, card: Target, via: Id | None, outcome: str, h: Id | None = None) -> None:
    """Подія `upload.used`: refs c-, k- (коли є), h- (коли є); codes — підсумок."""
    refs = (card.card, *(() if via is None else (via,)), *(() if h is None else (h,)))
    append(tx, EventType.UPLOAD_USED, showcase=card.showcase, refs=refs, codes=(Code(outcome),))


def put_image(tx: Connection, card: Target, data: bytes, via: Id | None) -> Put | Refusal:
    """Малюнок `data` для картки `card` (програма `via`, None — сторінка): `Put` чи відмова з полем `picture`.

    Понад `ARMOR_MAX_IMAGE_BYTES` — `Refusal(size)`; не JPEG, PNG чи BMP — `Refusal(format)`: до Google не звертались.
    `rejected` — `Put` зі станом `rejected` (той, хто кличе, каже `rejection`). Збій Model Armor чи Cloud Storage —
    `Refusal(fault)`: рядка немає, об'єкти цього `h-` стерто в обох бакетах. Подія — у `tx` в усіх випадках; збій
    бази — так само стерто, а помилка psycopg іде далі.
    """
    if len(data) > ARMOR_MAX_IMAGE_BYTES:
        used(tx, card, via, ErrorCode.SIZE.value)
        return Refusal(ErrorCode.SIZE, FIELD)
    mime = kind_of(data)
    if mime is None:
        used(tx, card, via, ErrorCode.FORMAT.value)
        return Refusal(ErrorCode.FORMAT, FIELD)
    h = Id("h", ids.new("h"))
    name = object_name(h, mime)
    try:
        where = storage.buckets()
        storage.put(where.quarantine, name, data, mime)
        verdict = screen_image(data, mime)
        if verdict.passed:
            storage.copy(where.quarantine, name, where.originals)
        storage.delete(where.quarantine, name)
    except (storage.StorageFailed, ArmorFailed):
        _erase_objects(name)
        used(tx, card, via, FAULT)
        return Refusal(ErrorCode.FAULT, None)
    state = ACCEPTED if verdict.passed else REJECTED
    try:
        tx.execute(
            "INSERT INTO human_text (id, showcase, kind, object, verdict, state, at, lang, card)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s)",
            (h.value, card.showcase.value, KIND, name, list(verdict.filters), state, datetime.now(UTC), card.card.value),
        )
        used(tx, card, via, state, h)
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
