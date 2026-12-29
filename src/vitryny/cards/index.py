"""Картки в колекціях Agent Retrieval (картка 41; Docs/architecture.md, «Колекції в Agent Retrieval», «Вітрини й
пошук»; Docs/flow.md, «Вітрина: від розмови до картки», кроки 6–7).

Вектор — лише з тексту картки, поки він ще в запиті й Model Armor його пропустив (`retrieval` оригіналів не читає):
модель багатомовна, тож картки різними мовами знаходять одна одну без кодів. Колекція — за видом:
`COLLECTION_PREFIX-skill`, `-need`, `-interest`, `-dating`, `-custom`. Об'єкт — номер c-, вид, мови, країна (немає —
порожньо), стан і вектор, а в `text` — той самий текст, який пропустив Model Armor і який показують сайт і
`member_text`: за ним працює пошук за словами. Поля `codes` немає (кодів змісту немає).

`set_state` — новий стан об'єкта (`card_withdraw` — `withdrawn`; нічна робота — `expired`, картка 47; постійний
запит — `standing`, картка 43); стан поза `LIVE` прибирає й `text`. `near` — картки, які знайшов би пошук із цією
карткою (і схожі на сторінці картки, картка 66), `similar` — скільки їх: колекція пари (Вмію — з Шукаю, Шукаю — з
Вмію, Інтереси, Романтичні знайомства й Власні вітрини — між собою), об'єкти станів `LIVE`, схожість за змістом не
нижче `SEARCH_FLOOR` (поріг власника, на якому закінчується видача), а за базою — картка `active`, `expires_at`
пізніше за зараз, хоч одна спільна мова, не своя вітрина; номерів, яких у базі немає (об'єкт лишився після збою), не
рахує.
"""

from collections.abc import Sequence

import psycopg

from vitryny.out.values import Id
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.embed import embed
from vitryny.settings.start import SEARCH_FLOOR

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"
STANDING = "standing"  # постійний запит (картка 43): лише в об'єкті колекції, у базі картка лишається `active`
LIVE = (ACTIVE, STANDING)  # стани об'єктів живих карток: їх беруть пошук, `near` і `similar`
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
    """Новий стан об'єкта картки; поза `LIVE` — без `text`. Об'єкта немає (картка до 41) — `False`."""
    return retrieval.set_state(kind, card.value, state, drop_text=state not in LIVE)


def near(
    tx: Connection, showcase: Id, card: Id, kind: str, langs: Sequence[str], values: Sequence[float]
) -> list[tuple[str, int]]:
    """Картки, які знайшов би пошук із карткою `card` вітрини `showcase` (див. опис модуля): (номер, схожість 0–100)
    у порядку колекції. Сайт (картка 66) кличе це з `search_path` pub — тоді `card` є view `pub.card`. Збій Google —
    `RetrievalFailed`."""
    found = [
        (number, similarity)
        for number, similarity in retrieval.query(PAIRS[kind], {"state": LIVE}, values, SEARCH_FLOOR)
        if number != card.value and similarity is not None
    ]
    if not found:
        return []
    rows = tx.execute(
        "SELECT id FROM card WHERE id = ANY(%s) AND kind = %s AND state = %s AND expires_at > now()"
        " AND langs && %s AND showcase <> %s",
        ([number for number, _ in found], PAIRS[kind], ACTIVE, list(langs), showcase.value),
    ).fetchall()
    kept = {str(row[0]) for row in rows}
    return [(number, similarity) for number, similarity in found if number in kept]


def similar(tx: Connection, showcase: Id, card: Id, kind: str, langs: Sequence[str], values: Sequence[float]) -> int:
    """Скільки карток знайшов би пошук із карткою `card` вітрини `showcase` (`near`). Збій Google —
    `RetrievalFailed`."""
    return len(near(tx, showcase, card, kind, langs, values))
