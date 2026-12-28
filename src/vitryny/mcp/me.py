"""Tool `me`: свій номер вітрини, її вік у днях і свої картки.

Номер — лише з token (`auth/token.py: Access`), аргументів tool не має. Карток ще немає — порожній список. Денних
лімітів, новачків і рівнів репутації немає (картка 73): як рахувати довіру, вирішує власник.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.values import Num
from vitryny.store import db

AGE_HI = 2**31 - 1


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
    age = max((datetime.now(UTC) - created).days, 0)
    return {"showcase": access.showcase, "age_days": Num(age, 0, AGE_HI), "cards": ()}
