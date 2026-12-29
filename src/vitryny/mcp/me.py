"""Tool `me`: свій номер вітрини, її вік у днях, свої картки й підключені акаунти.

Номер — лише з token (`auth/token.py: Access`), аргументів tool не має. Картки — `cards/withdraw.py: mine` (картка
39): номер, вид, стан і `until`, тексту немає. Денних
лімітів, новачків і рівнів репутації немає (картка 73): як рахувати довіру, вирішує власник.

Підключені акаунти (картка 74, `auth/accounts.py: linked`): `accounts` — сервіси (github, linkedin, facebook,
instagram), без номерів і ключів; `accounts_url` — адреса сторінки `/accounts`, яку agent дає людині: OAuth сервісу
проходить людина у своєму браузері під passkey, agent сам не може.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

from vitryny.auth.accounts import linked
from vitryny.auth.token import Access
from vitryny.cards.withdraw import mine
from vitryny.out.encode import Value
from vitryny.out.values import Code, Link, Num
from vitryny.store import db

AGE_HI = 2**31 - 1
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
    age = max((datetime.now(UTC) - created).days, 0)
    return {
        "showcase": access.showcase,
        "age_days": Num(age, 0, AGE_HI),
        "cards": cards,
        "accounts": accounts,
        "accounts_url": Link(ACCOUNTS_PATH),
    }
