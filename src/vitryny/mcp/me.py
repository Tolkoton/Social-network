"""Tool `me`: свій номер вітрини, її вік у днях, свої картки, підключені акаунти й довіра.

Номер — лише з token (`auth/token.py: Access`), аргументів tool не має. Картки — `cards/withdraw.py: mine` (картка
39): номер, вид, стан і `until`, тексту немає. Денних лімітів, новачків і рівнів репутації немає (картка 73).

Довіра (картка 55): `reputation` — свій бал з таблиці `trust` (`rep/trust.py: value`), який рахує нічна робота; рядка
ще немає (вітрина новіша за останню ніч) — 0.

Підключені акаунти (картка 74, `auth/accounts.py: linked`): `accounts` — лише сервіси, підключені до вітрини (google
— лише вхід, довіри не дає, картка 84), без номерів і ключів; сервісу, якого не ввімкнено й не підключено, там немає,
а підключений лишається і після вимкнення сервісу (картка 86, як рядок з «Disconnect» на `/accounts`); опис tool
назв сервісів не перелічує; `accounts_url` — адреса сторінки `/accounts`, яку agent дає людині: OAuth сервісу
проходить людина у своєму браузері під passkey, agent сам не може.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

from vitryny.auth.accounts import linked
from vitryny.auth.token import Access
from vitryny.cards.withdraw import mine
from vitryny.out.encode import Value
from vitryny.out.values import Code, Link, Num
from vitryny.rep import trust
from vitryny.store import db

AGE_HI = 2**31 - 1
TRUST_HI = trust.TRUST_HI
ACCOUNTS_PATH = "/accounts"  # `pages/accounts.py: PATH` (mcp не імпортує pages)


class NoAccess(Exception):
    """`me` без token: `mcp/server.py` таких викликів не пропускає."""


def me(access: Access | None, _: Mapping[str, object]) -> Value:
    if access is None:
        raise NoAccess("me: без token")
    with db.connect() as conn:
        row = conn.execute("SELECT created_at FROM showcase WHERE id = %s", (access.showcase.value,)).fetchone()
        created = row[0] if row is not None else None
        if not isinstance(created, datetime):
            raise NoAccess("me: вітрини token немає")
        cards = mine(conn, access.showcase)
        accounts = tuple(Code(provider) for provider in linked(conn, access.showcase))
        reputation = trust.value(conn, access.showcase)
    age = max((datetime.now(UTC) - created).days, 0)
    return {
        "showcase": access.showcase,
        "age_days": Num(age, 0, AGE_HI),
        "cards": cards,
        "accounts": accounts,
        "accounts_url": Link(ACCOUNTS_PATH),
        "reputation": Num(reputation, 0, TRUST_HI),
    }
