"""Tool `me`: свій номер вітрини, її вік у днях, рівень репутації, залишок денних лімітів і свої картки.

Номер — лише з token (`auth/token.py: Access`), аргументів tool не має. Рівень — 0, доки немає репутації
(картки 55, 62); карток ще немає — порожній список. `limits` — залишок кожного виду з `settings/limits.py` на сьогодні
(доба UTC), `Num` від 0 до найбільшого `hi` важелів свого виду.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.values import Num
from vitryny.settings import limits
from vitryny.store import db

AGE_HI = 2**31 - 1
LEVEL_LO, LEVEL_HI = 0, 5  # Docs/architecture.md, «Репутація»: рівень від 0 до 5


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
        left = {
            kind: Num(limits.remaining(conn, access.showcase, kind), 0, limits.hi(conn, kind))
            for kind in limits.KINDS
        }
    age = max((datetime.now(UTC) - created).days, 0)
    return {
        "showcase": access.showcase,
        "age_days": Num(age, 0, AGE_HI),
        "reputation": Num(0, LEVEL_LO, LEVEL_HI),
        "limits": left,
        "cards": (),
    }
