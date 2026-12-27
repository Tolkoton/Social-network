"""Читання слів і малюнків людей. Замок 3: прямо імпортують лише `vitryny.pages` і `vitryny.human` (.importlinter)."""

import psycopg

from vitryny.base import ids
from vitryny.human import storage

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
