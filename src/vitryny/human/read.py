"""Читання слів і малюнків людей. Замок 3: прямо імпортують лише `vitryny.pages` і `vitryny.human` (.importlinter)."""

import psycopg

from vitryny.base import ids
from vitryny.human import storage
from vitryny.human.image import KIND as IMAGE_KIND
from vitryny.human.image import TYPES as IMAGE_TYPES

Connection = psycopg.Connection[tuple[object, ...]]


class Unreadable(LookupError):
    """Такого тексту немає або він не `accepted` (відхилений чи стертий). Без номера й вмісту."""


def read(tx: Connection, h: str) -> str:
    """Текст людини `h-…`: лише стан `accepted` і лише з `ORIGINALS_BUCKET`. Інакше — `Unreadable`.

    Збій Cloud Storage — `storage.StorageFailed`.
    """
    try:
        ids.parse("h", h)
    except ValueError:
        raise Unreadable("не номер h-") from None
    row = tx.execute("SELECT kind, object, state FROM human_text WHERE id = %s", (h,)).fetchone()
    if row is None:
        raise Unreadable("тексту немає")
    kind, name, state = row
    if kind != "text" or state != "accepted" or not isinstance(name, str):
        raise Unreadable("текст не accepted")
    return storage.read(storage.buckets().originals, name).decode("utf-8")


def images(tx: Connection, card: str) -> list[str]:
    """Номери `h-` малюнків картки `card` у стані `accepted`, від старших (картка 44)."""
    rows = tx.execute(
        "SELECT id FROM human_text WHERE card = %s AND kind = %s AND state = 'accepted' ORDER BY at, id",
        (card, IMAGE_KIND),
    ).fetchall()
    return [str(row[0]) for row in rows]


def read_image(tx: Connection, h: str) -> tuple[bytes, str]:
    """Малюнок людини `h-…` і його тип (`image/jpeg|png|bmp`): лише стан `accepted`, лише з `ORIGINALS_BUCKET`.
    Інакше — `Unreadable`. Збій Cloud Storage — `storage.StorageFailed`."""
    try:
        ids.parse("h", h)
    except ValueError:
        raise Unreadable("не номер h-") from None
    row = tx.execute("SELECT kind, object, state FROM human_text WHERE id = %s", (h,)).fetchone()
    if row is None:
        raise Unreadable("малюнка немає")
    kind, name, state = row
    if kind != IMAGE_KIND or state != "accepted" or not isinstance(name, str):
        raise Unreadable("малюнок не accepted")
    mime = IMAGE_TYPES.get(name.rpartition(".")[2])
    if mime is None:
        raise Unreadable("об'єкт без розширення формату")
    return storage.read(storage.buckets().originals, name), mime
