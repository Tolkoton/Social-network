"""Видалити вітрину (картка 56; Docs/architecture.md, «Що відкриває token, а що passkey»: «Видалити вітрину —
Passkey»). Кличе лише `pages/delete.py` після свіжого passkey цієї самої вітрини чи, у вітрини без passkey, після
свіжого входу через її сервіс входу (картка 87, `auth/accounts.py: Confirmed`).

`delete_showcase(conn, showcase) -> Counts | Refusal`. Спершу зовнішнє, повторюване й поза транзакцією:
`human/erase.py: erase_objects` для кожного рядка `human_text` вітрини (тексти карток, ідей, аргументів, запитів,
відповідей, підсумків, слова чату й малюнки — без кодів усе це її `human_text`) і `retrieval.collections.delete`
для об'єкта кожної її картки в колекції її виду (об'єкт несе `text` картки). Тоді одна транзакція: вітрина
`FOR UPDATE` (вона не `active` — `Refusal(state)`, нічого не змінено); те, що з'явилося між зовнішнім кроком і
транзакцією (agent ще писав), стирається тут же — до першої події, тож lock журналу на час Google не тримається;
`human.erase(…, objects=False)` для кожного рядка `accepted` (стан `erased`, подія `text.erased`); усі token вітрини
(усіх видів: доступи програм, коди для Muse, сесії сторінок, адреси малюнків і сторінок) — `revoked_at`; рядки
`passkey` стерто (`/passkey/existing/known` тоді каже `known=false`, і менеджер ключів забуде ключ); картки —
`deleted` (знята оператором, `removed`, лишається такою), постійний запит знято; її `chat_message` і
`subscription` стерто; запити `pending`, де вона одна зі сторін, — `expired`; її підключені акаунти (картка 74,
`auth/accounts.py: unlink_all`) — стерто, на кожен подія `account.unlinked`; вітрина — `deleted`; подія
`showcase.deleted` (refs a-, nums — скільки чого). Номер лишається в `showcase`, тож нова вітрина його не візьме.
Ідеї, аргументи, голоси, підтвердження й запити (крім `pending`) лишаються без тексту (його `human_text` —
`erased`); журнал — як є: у ньому лише номери, коди подій і числа.

Збій Cloud Storage чи Agent Retrieval — `Refusal(fault)`: у базі нічого не змінено, повтор доробить решту.
Відкритий сайт окремого кроку не має: будівник `vitryny-pub` бере `showcase.deleted` з `pub.change` (картка 65).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny.auth.accounts import unlink_all
from vitryny.human import storage
from vitryny.human.erase import erase, erase_objects
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id, Num
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.client import RetrievalFailed
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"
DELETED = "deleted"
REMOVED = "removed"  # знята оператором картка (картка 69): лишається такою
PENDING, EXPIRED = "pending", "expired"
COUNT_HI = 2**31 - 1


@dataclass(frozen=True)
class Counts:
    """Скільки чого стерто чи вимкнено (для сторінки, `vn page delete` і nums події)."""

    texts: int  # тексти й малюнки, що були `accepted`, — тепер `erased`
    objects: int  # рядків `human_text`, чиї об'єкти стерто в обох бакетах
    cards: int  # картки, що стали `deleted`
    indexed: int  # об'єкти карток, стерті з колекцій
    tokens: int
    passkeys: int
    messages: int
    subscriptions: int
    requests: int  # запити `pending` → `expired`
    accounts: int  # підключені акаунти (картка 74): рядки `account_link` стерто, на кожен — `account.unlinked`

    def nums(self) -> dict[str, Num]:
        values = {
            "texts": self.texts,
            "cards": self.cards,
            "tokens": self.tokens,
            "passkeys": self.passkeys,
            "messages": self.messages,
            "subscriptions": self.subscriptions,
            "requests": self.requests,
            "accounts": self.accounts,
        }
        return {key: Num(value, 0, COUNT_HI) for key, value in values.items()}


class _Failed(Exception):
    """Збій зовнішнього кроку (Cloud Storage чи Agent Retrieval) у транзакції: відкотити."""


def delete_showcase(conn: Connection, showcase: Id) -> Counts | Refusal:
    """Видалити вітрину `showcase` (див. опис модуля); `conn` — з'єднання в autocommit (`store/db.py: connect`)."""
    texts = _texts(conn, showcase)
    cards = _cards(conn, showcase)
    try:
        for h in texts:
            erase_objects(h, conn)
        for number, kind in cards:
            retrieval.delete(kind, number)
    except (storage.StorageFailed, RetrievalFailed):
        return Refusal(ErrorCode.FAULT, None)
    try:
        with db.transaction(conn) as tx:
            return _commit(tx, showcase, set(texts), set(cards))
    except _Failed:
        return Refusal(ErrorCode.FAULT, None)


def _texts(conn: Connection, showcase: Id, lock: bool = False) -> list[str]:
    """Номери h- усіх рядків `human_text` вітрини (будь-якого стану); `lock` — `FOR UPDATE` у транзакції."""
    query = "SELECT id FROM human_text WHERE showcase = %s ORDER BY at, id" + (" FOR UPDATE" if lock else "")
    return [str(row[0]) for row in conn.execute(query, (showcase.value,)).fetchall()]


def _cards(conn: Connection, showcase: Id, lock: bool = False) -> list[tuple[str, str]]:
    """(c-, вид) усіх карток вітрини; `lock` — `FOR UPDATE` у транзакції."""
    query = "SELECT id, kind FROM card WHERE showcase = %s ORDER BY created_at, id" + (" FOR UPDATE" if lock else "")
    return [(str(row[0]), str(row[1])) for row in conn.execute(query, (showcase.value,)).fetchall()]


def _commit(tx: Connection, showcase: Id, erased: set[str], indexed: set[tuple[str, str]]) -> Counts | Refusal:
    owner = showcase.value
    row = tx.execute("SELECT state FROM showcase WHERE id = %s FOR UPDATE", (owner,)).fetchone()
    if row is None or row[0] != ACTIVE:
        return Refusal(ErrorCode.STATE, None)
    texts = _texts(tx, showcase, lock=True)
    cards = _cards(tx, showcase, lock=True)
    # Що agent дописав між зовнішнім кроком і транзакцією: до першої події, поки lock журналу не взято.
    try:
        for h in texts:
            if h not in erased:
                erase_objects(h, tx)
        for card in cards:
            if card not in indexed:
                retrieval.delete(card[1], card[0])
    except (storage.StorageFailed, RetrievalFailed):
        raise _Failed() from None
    accepted = tx.execute(
        "SELECT id FROM human_text WHERE showcase = %s AND state = 'accepted' ORDER BY at, id", (owner,)
    ).fetchall()
    for found in accepted:
        done = erase(tx, str(found[0]), objects=False)
        if isinstance(done, Refusal):
            raise _Failed()
    now = datetime.now(UTC)
    tokens = tx.execute(
        "UPDATE token SET revoked_at = %s WHERE showcase = %s AND revoked_at IS NULL", (now, owner)
    ).rowcount
    passkeys = tx.execute("DELETE FROM passkey WHERE showcase = %s", (owner,)).rowcount
    deleted = tx.execute(
        "UPDATE card SET state = %s, standing = false WHERE showcase = %s AND state NOT IN (%s, %s)",
        (DELETED, owner, REMOVED, DELETED),
    ).rowcount
    messages = tx.execute("DELETE FROM chat_message WHERE showcase = %s", (owner,)).rowcount
    subscriptions = tx.execute("DELETE FROM subscription WHERE showcase = %s", (owner,)).rowcount
    requests = tx.execute(
        "UPDATE request SET state = %s WHERE state = %s AND (from_showcase = %s OR to_showcase = %s)",
        (EXPIRED, PENDING, owner, owner),
    ).rowcount
    accounts = unlink_all(tx, showcase)
    tx.execute("UPDATE showcase SET state = %s WHERE id = %s", (DELETED, owner))
    counts = Counts(
        texts=len(accepted),
        objects=len(texts),
        cards=deleted,
        indexed=len(cards),
        tokens=tokens,
        passkeys=passkeys,
        messages=messages,
        subscriptions=subscriptions,
        requests=requests,
        accounts=accounts,
    )
    append(tx, EventType.SHOWCASE_DELETED, showcase=showcase, refs=(showcase,), nums=counts.nums())
    return counts
