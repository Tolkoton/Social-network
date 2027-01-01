"""Злиття двійника (картка 89; власник 2027-01-01: «Вони мають змерджитись в кінці, не може бути куча аккаунтів, це
капець.»; Docs/architecture.md, «Підключені акаунти»). Кличе лише `pages/accounts.py`.

Людина в сесії вітрини A тисне «Connect {Service}» на `/accounts`, а акаунт сервісу вже належить іншій вітрині B
(`auth/accounts.py: back` → `Twin`). Свіжий вхід у сервіс щойно довів, що людина володіє тим акаунтом, а отже й B.
Напрям один: B зливається в A — у вітрину, в якій людина зараз.

`preview(A, B)` — що переїде (для сторінки злиття): `Preview` з числами B; у A і B є акаунти того самого сервісу
(різні) — `Both(сервіс)` (перший у порядку `PROVIDERS`); A = B чи котрась не active — None.

`merge(A, B, сервіс, key) -> Counts | Both | None` — одна транзакція. Обидві вітрини `FOR UPDATE` (за номером, щоб два
злиття навхрест не чекали одне одного); котрась не active, A = B, акаунт (сервіс, key) уже не в B — None; у A і B є
акаунти того самого сервісу — `Both`; в обох випадках нічого не змінено. Інакше все, що має стовпець вітрини B,
переходить до A (таблиці — з `store/migrations/*.sql`): `account_link`, `passkey` (вхід ключем B тепер веде до A),
`token` усіх видів (доступи програм, коди, сесії сторінок, адреси малюнків і сторінок — не відкликаються: agents B
далі діють як A, підключати знову не треба), `human_text`, `card`, `subscription`, `idea`, `argument`, `vote`,
`request` (`from_showcase`, `to_showcase`), `chat_message`, `confirmation`, `search_page`, `idea_page`. Подвійне —
лише A: підписка на ту саму тему, аргумент тієї самої сторони за ту саму ідею, голос за ту саму ідею (рядки B стерто,
`dropped`). Запити між A і B (рукостискання й лайки між ними) стерто разом з їхнім чатом і підтвердженнями
(`removed`); тексти лишаються рядками `human_text` A. `trust` B лишається до ночі: `rep/trust.py` рахує лише active, а
бал A перераховує нічна робота, як завжди. B — стан `merged`, `merged_into` — A: не входить (passkey, сервіси, сесії —
усе вже A), у переліках не видно (усі вони беруть лише active). Подія `showcase.merged` (showcase A, refs — B, A;
nums — `Counts`). Сайт окремого кроку не має: будівник бере `showcase.merged` з `pub.change` і `pub.workshop_change`
(міграція 0031) і перескладає картки A й теми Майстерні.
"""

from dataclasses import asdict, dataclass

import psycopg

from vitryny.auth import session as sessions
from vitryny.auth.accounts import PROVIDERS
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Id, Num
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"
MERGED = "merged"
COUNT_HI = 2**31 - 1
_GONE_CARDS = ("removed", "deleted")  # картки, яких сторінка злиття не рахує: зняті оператором чи стерті
_WITHDRAWN_IDEA = "withdrawn"
# Таблиці, де рядок вітрини B просто стає рядком A (подвійних бути не може): назва й стовпець вітрини.
_PLAIN = (
    ("account_link", "showcase"),
    ("passkey", "showcase"),
    ("token", "showcase"),
    ("human_text", "showcase"),
    ("card", "showcase"),
    ("idea", "showcase"),
    ("request", "from_showcase"),
    ("request", "to_showcase"),
    ("chat_message", "showcase"),
    ("confirmation", "showcase"),
    ("search_page", "showcase"),
    ("idea_page", "showcase"),
)
# Таблиці, де в A вже може бути той самий рядок: назва і стовпці, що разом з вітриною роблять його тим самим.
_PAIRED = (
    ("subscription", ("topic",)),
    ("argument", ("idea", "side")),
    ("vote", ("idea",)),
)


@dataclass(frozen=True)
class Preview:
    """Що переїде з B у A (сторінка злиття): картки (крім знятих оператором), програми (як «Your apps»), підписки,
    ідеї (крім знятих) і голоси."""

    source: Id
    cards: int
    agents: int
    subscriptions: int
    ideas: int
    votes: int


@dataclass(frozen=True)
class Both:
    """У A і B є акаунти того самого сервісу (різні): спершу одну відключити."""

    provider: str


@dataclass(frozen=True)
class Counts:
    """Скільки рядків B стало рядками A (nums `showcase.merged`); `dropped` — подвійних прибрано, `removed` — запитів
    між A і B стерто."""

    accounts: int
    passkeys: int
    tokens: int
    texts: int
    cards: int
    subscriptions: int
    ideas: int
    arguments: int
    votes: int
    requests: int
    messages: int
    confirmations: int
    dropped: int
    removed: int

    def nums(self) -> dict[str, Num]:
        return {name: Num(value, 0, COUNT_HI) for name, value in asdict(self).items()}


def preview(owner: Id, source: Id) -> Preview | Both | None:
    """Числа B для сторінки злиття; у обох той самий сервіс — `Both`; A = B чи котрась не active — None."""
    with db.connect() as conn:
        states = _states(conn, owner, source)
        if owner == source or states.get(owner.value) != ACTIVE or states.get(source.value) != ACTIVE:
            return None
        both = _both(conn, owner, source)
        if both is not None:
            return Both(both)
        row = conn.execute(
            "SELECT (SELECT count(*) FROM card WHERE showcase = %s AND state <> ALL(%s)),"
            " (SELECT count(*) FROM subscription WHERE showcase = %s),"
            " (SELECT count(*) FROM idea WHERE showcase = %s AND state <> %s),"
            " (SELECT count(*) FROM vote WHERE showcase = %s)",
            (source.value, list(_GONE_CARDS), source.value, source.value, _WITHDRAWN_IDEA, source.value),
        ).fetchone()
    cards, subscriptions, ideas, votes = (int(str(value)) for value in row) if row is not None else (0, 0, 0, 0)
    return Preview(source, cards, len(sessions.apps(source)), subscriptions, ideas, votes)


def merge(owner: Id, source: Id, provider: str, key: str) -> Counts | Both | None:
    """Злити B (`source`) у A (`owner`) однією транзакцією (див. опис модуля); `provider` і `key` — акаунт, яким людина
    щойно довела, що B її."""
    with db.connect() as conn, db.transaction(conn) as tx:
        return _commit(tx, owner, source, provider, key)


def _states(conn: Connection, owner: Id, source: Id, lock: bool = False) -> dict[str, object]:
    """Стан обох вітрин за номером; `lock` — `FOR UPDATE` за порядком номерів."""
    query = "SELECT id, state FROM showcase WHERE id = ANY(%s) ORDER BY id" + (" FOR UPDATE" if lock else "")
    return {str(row[0]): row[1] for row in conn.execute(query, ([owner.value, source.value],)).fetchall()}


def _both(conn: Connection, owner: Id, source: Id) -> str | None:
    """Сервіс, акаунти якого є і в A, і в B (перший за `PROVIDERS`); немає — None."""
    rows = conn.execute(
        "SELECT a.provider FROM account_link a JOIN account_link b ON b.provider = a.provider"
        " WHERE a.showcase = %s AND b.showcase = %s",
        (owner.value, source.value),
    ).fetchall()
    found = {str(row[0]) for row in rows}
    return next((provider for provider in PROVIDERS if provider in found), None)


def _commit(tx: Connection, owner: Id, source: Id, provider: str, key: str) -> Counts | Both | None:
    a, b = owner.value, source.value
    states = _states(tx, owner, source, lock=True)
    if a == b or states.get(a) != ACTIVE or states.get(b) != ACTIVE:
        return None
    held = tx.execute(
        "SELECT 1 FROM account_link WHERE provider = %s AND key = %s AND showcase = %s", (provider, key, b)
    ).fetchone()
    if held is None:
        return None
    both = _both(tx, owner, source)
    if both is not None:
        return Both(both)
    # Запити між A і B — стерти до переносу: інакше в одного запиту обидві сторони — A (CHECK таблиці request).
    between = [
        str(row[0])
        for row in tx.execute(
            "SELECT id FROM request WHERE (from_showcase = %s AND to_showcase = %s)"
            " OR (from_showcase = %s AND to_showcase = %s)",
            (a, b, b, a),
        ).fetchall()
    ]
    tx.execute("DELETE FROM chat_message WHERE request = ANY(%s)", (between,))
    tx.execute("DELETE FROM confirmation WHERE request = ANY(%s)", (between,))
    removed = tx.execute("DELETE FROM request WHERE id = ANY(%s)", (between,)).rowcount
    dropped = 0
    moved: dict[str, int] = {}
    for table, same in _PAIRED:
        match = " AND ".join(f"x.{column} = y.{column}" for column in same)
        dropped += tx.execute(
            f"DELETE FROM {table} y WHERE y.showcase = %s"
            f" AND EXISTS (SELECT 1 FROM {table} x WHERE x.showcase = %s AND {match})",
            (b, a),
        ).rowcount
        moved[table] = tx.execute(f"UPDATE {table} SET showcase = %s WHERE showcase = %s", (a, b)).rowcount
    for table, column in _PLAIN:
        count = tx.execute(f"UPDATE {table} SET {column} = %s WHERE {column} = %s", (a, b)).rowcount
        moved[table] = moved.get(table, 0) + count
    tx.execute("UPDATE showcase SET state = %s, merged_into = %s WHERE id = %s", (MERGED, a, b))
    counts = Counts(
        accounts=moved["account_link"],
        passkeys=moved["passkey"],
        tokens=moved["token"],
        texts=moved["human_text"],
        cards=moved["card"],
        subscriptions=moved["subscription"],
        ideas=moved["idea"],
        arguments=moved["argument"],
        votes=moved["vote"],
        requests=moved["request"],
        messages=moved["chat_message"],
        confirmations=moved["confirmation"],
        dropped=dropped,
        removed=removed,
    )
    append(tx, EventType.SHOWCASE_MERGED, showcase=owner, refs=(source, owner), nums=counts.nums())
    return counts
