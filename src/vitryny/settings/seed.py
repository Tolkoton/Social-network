"""Засів тем і важелів зі `settings/start.py` (картка 23): кличе його `vn db migrate` після міграцій.

Відсутні теми й важелі додає, і кожному новому важелю — `setting` версії 1 (`by` = `seed`) і подію
`setting.changed`. Наявним темам оновлює назву, наявним важелям — тему, назву, межі й вибори; значень не чіпає.
Вид важеля не міняється, а чинне значення має лишитися в нових межах — інакше `SeedRefused`, нічого не записано.
"""

from vitryny.settings import Connection, Current, current
from vitryny.settings.change import SEED, write
from vitryny.settings.start import CHOICE, LEVERS, NUMBER, TOPICS, Lever


class SeedRefused(Exception):
    """`settings/start.py` не годиться для того, що вже в базі: код важеля в тексті, значення — ні."""


def _fits(lever: Lever, value: int | str) -> bool:
    if lever.kind == CHOICE:
        return isinstance(value, str) and value in lever.choices
    return (
        isinstance(value, int)
        and lever.lo is not None
        and lever.hi is not None
        and lever.lo <= value <= lever.hi
    )


def seed(tx: Connection) -> int:
    """Теми й важелі зі `start.py` у транзакції `tx`; повертає, скільки важелів засіяно (повтор — 0)."""
    for code, label in TOPICS.items():
        tx.execute(
            "INSERT INTO topic (code, label) VALUES (%s, %s) ON CONFLICT (code) DO UPDATE SET label = EXCLUDED.label"
            " WHERE topic.label IS DISTINCT FROM EXCLUDED.label",
            (code, label),
        )
    seeded = 0
    for lever in LEVERS:
        if lever.kind not in (NUMBER, CHOICE) or not _fits(lever, lever.start):
            raise SeedRefused(f"засів: старт {lever.code} поза межами чи виборами")
        choices = list(lever.choices) if lever.kind == CHOICE else None
        row = tx.execute("SELECT kind FROM lever WHERE code = %s FOR UPDATE", (lever.code,)).fetchone()
        if row is None:
            tx.execute(
                "INSERT INTO lever (code, topic, label, kind, lo, hi, choices) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (lever.code, lever.topic, lever.label, lever.kind, lever.lo, lever.hi, choices),
            )
            fresh = Current(
                lever.code, lever.topic, lever.label, lever.kind, lever.lo, lever.hi, lever.choices, lever.start, 0
            )
            write(tx, fresh, lever.start, SEED, 1)
            seeded += 1
            continue
        if row[0] != lever.kind:
            raise SeedRefused(f"засів: вид {lever.code} у базі інший")
        if not _fits(lever, current(tx, lever.code).value):
            raise SeedRefused(f"засів: чинне значення {lever.code} поза новими межами чи виборами")
        tx.execute(
            "UPDATE lever SET topic = %s, label = %s, lo = %s, hi = %s, choices = %s WHERE code = %s",
            (lever.topic, lever.label, lever.lo, lever.hi, choices, lever.code),
        )
    return seeded
