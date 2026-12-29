"""Постійні запити й збіги (картка 43; Docs/architecture.md, «Як працює пошук», крок 5, «Колекції в Agent Retrieval»,
«Tools для agents» — `search`, `news`).

`mark` — у другій транзакції `search` своєю карткою, коли видача порожня: картка `active` стає постійним запитом —
стан її об'єкта в колекції `standing` (`cards/index.py: set_state`; Google — до `append`, замок журналу на нього не
тримається), `card.standing = true` (у базі `card.state` лишається `active`) і подія `card.standing` (refs — c-).
Картка вже постійна — нічого не пише. `search` цією карткою віддає `standing_query: true`, доки вона постійна.

Постійний запит живе, доки картка `active` і строк не минув: збіг його не знімає; `card_withdraw` скидає його разом
зі станом картки (`cards/withdraw.py`), а картка з минулим строком збігів не дає (відбір бази нижче).

Збіг — коли публікується нова картка (`card_publish`, `cards/publish.py: add`), у два кроки, щоб виклик Google не йшов
під замком журналу:
1. `near` — до рядка нової картки й подій: `retrieval.collections.query` у колекції пари виду (Вмію ↔ Шукаю, Інтереси
   ↔ Інтереси, Романтичні знайомства ↔ Романтичні знайомства; `cards/index.py: PAIRS`) з фільтром стану `standing`
   і вектором нової картки; лишаються об'єкти зі схожістю за змістом не нижче `SEARCH_FLOOR` (поріг власника; окремого
   порогу збігу немає, власник 2026-12-28). Кількості не обмежуємо: лише межа Google `PAGE_MAX`.
2. `check` — після `card.published` у тій самій транзакції: той самий відбір бази, що в `search`, лише в зворотний бік —
   постійна картка є, того виду, `active`, `standing`, строк не минув, вітрина її власника `active` і не вітрина нової
   картки, хоч одна спільна мова з новою карткою; власникові без `probe` картка перевірочної вітрини не пасує
   (перевірочному — пасує будь-яка). Країною не відбирає: постійний запит її не зберігає. Номерів, яких у базі немає,
   немає й у збігах. Кожна — подія `match.found`: showcase — власник постійного запиту; refs — постійна картка, тоді
   нова; nums — `similarity`. Їх рахує `news` (`matches`).
"""

from collections.abc import Sequence

import psycopg

from vitryny.cards import index
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Id, Num
from vitryny.retrieval import collections as retrieval
from vitryny.settings.start import SEARCH_FLOOR

Connection = psycopg.Connection[tuple[object, ...]]

SIMILARITY_HI = 100


class Broken(Exception):
    """Рядок `card` не того виду: у базу писали повз `cards`. Текст без значень."""


def mark(tx: Connection, showcase: Id, card: Id) -> bool:
    """Своя картка `card` вітрини `showcase`, що щойно нікого не знайшла, стає постійним запитом. Повертає, чи вона
    постійна тепер: картка вже не `active`, строк минув чи не своя (між транзакціями `search` її зняли) — `False`,
    нічого не записано; уже постійна — `True`, нічого не записано. Збій Google — `RetrievalFailed`."""
    row = tx.execute(
        "SELECT kind, standing FROM card WHERE id = %s AND showcase = %s AND state = %s AND expires_at > now()"
        " FOR UPDATE",
        (card.value, showcase.value, index.ACTIVE),
    ).fetchone()
    if row is None:
        return False
    kind, standing = row
    if standing is True:
        return True
    if not isinstance(kind, str):
        raise Broken("standing: вид не рядок")
    index.set_state(kind, card, index.STANDING)
    tx.execute("UPDATE card SET standing = true WHERE id = %s", (card.value,))
    append(tx, EventType.CARD_STANDING, showcase=showcase, refs=(card,))
    return True


def near(kind: str, values: Sequence[float]) -> list[tuple[str, int]]:
    """Крок 1: постійні запити в колекції пари виду `kind`, до яких близька нова картка з вектором `values`, —
    (номер, схожість 0–100), не нижче `SEARCH_FLOOR`. Збій Google — `RetrievalFailed`."""
    found = retrieval.query(index.PAIRS[kind], {"state": index.STANDING}, values, SEARCH_FLOOR)
    return [(number, similarity) for number, similarity in found if similarity is not None]


def check(tx: Connection, showcase: Id, card: Id, langs: Sequence[str], found: Sequence[tuple[str, int]]) -> int:
    """Крок 2: для кожної постійної картки з `found`, що пройшла відбір бази, — подія `match.found`; повертає, скільки."""
    numbers = [number for number, _ in found if number != card.value]
    if not numbers:
        return 0
    rows = tx.execute(
        "SELECT c.id, c.showcase FROM card c JOIN showcase s ON s.id = c.showcase"
        " WHERE c.id = ANY(%s) AND c.state = %s AND c.standing AND c.expires_at > now() AND s.state = %s"
        " AND c.showcase <> %s AND c.langs && %s"
        " AND (s.probe OR NOT (SELECT probe FROM showcase WHERE id = %s))",
        (numbers, index.ACTIVE, index.ACTIVE, showcase.value, list(langs), showcase.value),
    ).fetchall()
    owners = {str(number): str(owner) for number, owner in rows}
    matched = 0
    for number, similarity in found:
        owner = owners.get(number)
        if owner is None:
            continue
        append(
            tx,
            EventType.MATCH_FOUND,
            showcase=Id("a", owner),
            refs=(Id("c", number), card),
            nums={"similarity": Num(similarity, 0, SIMILARITY_HI)},
        )
        matched += 1
    return matched
