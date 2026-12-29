"""Картки в колекціях Agent Retrieval (картка 41; Docs/architecture.md, «Колекції в Agent Retrieval», «Вітрини й
пошук»; Docs/flow.md, «Вітрина: від розмови до картки», кроки 6–7).

Вектор — лише з тексту картки, поки він ще в запиті й Model Armor його пропустив (`retrieval` оригіналів не читає):
модель багатомовна, тож картки різними мовами знаходять одна одну без кодів. Колекція — за видом:
`COLLECTION_PREFIX-skill`, `-need`, `-interest`, `-dating`, `-custom`. Об'єкт — номер c-, вид, мови, країна (немає —
порожньо), стан і вектор, а в `text` — той самий текст, який пропустив Model Armor і який показують сайт і
`member_text`: за ним працює пошук за словами. Поля `codes` немає (кодів змісту немає).

`set_state` — новий стан об'єкта (`card_withdraw` — `withdrawn`; нічна робота — `expired`, картка 47); стан не
`active` прибирає й `text`. `similar` — скільки карток знайшов би пошук із цією карткою: колекція пари (Вмію — з
Шукаю, Шукаю — з Вмію, Інтереси, Романтичні знайомства й Власні вітрини — між собою), схожість за змістом не нижче
`SEARCH_FLOOR` (поріг власника, на якому закінчується видача), а за базою — картка `active`, `expires_at` пізніше за
зараз, хоч одна спільна мова, не своя вітрина; номерів, яких у базі немає (об'єкт лишився після збою), не рахує.
"""

from collections.abc import Sequence

import psycopg

from vitryny.out.values import Id
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.embed import embed
from vitryny.settings.start import SEARCH_FLOOR

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"
# З чим порівнюється картка кожного виду (Docs/architecture.md, «Вітрини й пошук», таблиця колекцій).
PAIRS = {"skill": "need", "need": "skill", "interest": "interest", "dating": "dating", "custom": "custom"}


def vector(words: str) -> list[float]:
    """Вектор картки — лише з її тексту; до транзакції. Збій Google — `RetrievalFailed`."""
    [found] = embed([words])
    return found


def index(card: Id, kind: str, langs: Sequence[str], country: str | None, words: str, values: Sequence[float]) -> None:
    """Об'єкт картки `card` у колекції її виду, стан `active`. Збій Google — `RetrievalFailed`."""
    retrieval.upsert(
        kind,
        retrieval.Obj(
            number=card.value,
            kind=kind,
            languages=tuple(langs),
            country=country or "",
            state=ACTIVE,
            vector=values,
            text=words,
        ),
    )


def set_state(kind: str, card: Id, state: str) -> bool:
    """Новий стан об'єкта картки; не `active` — без `text`. Об'єкта немає (картка до 41) — `False`."""
    return retrieval.set_state(kind, card.value, state, drop_text=state != ACTIVE)


def similar(tx: Connection, showcase: Id, card: Id, kind: str, langs: Sequence[str], values: Sequence[float]) -> int:
    """Скільки карток знайшов би пошук із карткою `card` вітрини `showcase` (див. опис модуля). Збій Google —
    `RetrievalFailed`."""
    near = retrieval.query(PAIRS[kind], {"state": ACTIVE}, values, SEARCH_FLOOR)
    numbers = [number for number, _ in near if number != card.value]
    if not numbers:
        return 0
    row = tx.execute(
        "SELECT count(*) FROM card WHERE id = ANY(%s) AND kind = %s AND state = %s AND expires_at > now()"
        " AND langs && %s AND showcase <> %s",
        (numbers, PAIRS[kind], ACTIVE, list(langs), showcase.value),
    ).fetchone()
    return int(row[0]) if row is not None and isinstance(row[0], int) else 0
