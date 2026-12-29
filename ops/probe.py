"""Перевірочні вітрини (картка 42, уточнення 5): `showcase.probe = true` і подія `ops.probe`.

База одна (власник 2026-12-27: «Не треба плодити різні бази»), тож вітрини, які створюють `vn login new`,
`vn login key`, `vn smoke` і `vn canary`, лежать поруч зі справжніми людьми. Пошук вітрині людини (`probe = false`)
карток перевірочних вітрин не віддає, перевірочна бачить усі (`search/find.py`); сайт (картка 65) бере той самий
стовпець. Людина приходить через OAuth і passkey зі своєї програми — її вітрину `vn` не позначає.

`mark` — одна вітрина за номером a-, власною транзакцією: уже позначена — нічого не пише.

`existing` — `vn probe existing`: вітрини до цієї картки, які створив `vn` (позначає їх, як `mark`). Ознаки — з
`ops/cli.py` і `ops/canary.py`, кожна певна:
- `vn-адреса` — token програми, яку реєструє `vn` чи canary: адреса повернення `DEFAULT_REDIRECT`
  (`http://127.0.0.1:8766/cb`, canary — з міткою в шляху) або документ CIMD, який `vn` віддає сам на
  `http://127.0.0.1:ПОРТ/…json` (`ops/cimd.py`);
- `vn-ключ` — passkey, чий credential id лежить у `.cache/vn/*/passkeys/*.json` (програмні ключі `vn`);
- `canary-muse` — вітрина з ключем Muse (token kind `key`), створена не пізніше ніж за `CANARY_MUSE_GAP` після вітрини
  з ознакою `vn-адреса` з міткою canary (`/cb/zq…` чи документ `zq….json`): canary проходить `/connect/new` новим
  програмним passkey (`backed_up` — ні: ключ не синхронізується) одразу після свого входу й ключа нікуди не пише
  (`ops/canary.py: _connect`).
Решта — не позначається й друкується номером: таку вітрину розрізнити певно не можна.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import psycopg

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Id
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

ROOT = Path(__file__).resolve().parent.parent
# Скільки після вітрини canary з'являється її вітрина Muse: у журналі 2026-12-27–29 — від 5 до 25 секунд
# (крок CIMD на dev — лише відмови, тож `/connect` іде одразу за входом). Це не обмеження системи, а ознака
# розпізнавання наявних вітрин; нові canary позначає сама.
CANARY_MUSE_GAP = timedelta(minutes=2)
_VN_PROGRAM = r"127\.0\.0\.1:8766/cb"
_VN_CIMD = r"^http://127\.0\.0\.1:[0-9]+/"
_CANARY_PROGRAM = r"127\.0\.0\.1:8766/cb/zq[a-z0-9]{10}"
_CANARY_CIMD = r"^http://127\.0\.0\.1:[0-9]+/zq[a-z0-9]{10}\.json$"


def mark_tx(tx: Connection, showcase: str) -> bool:
    """У транзакції `tx`: вітрина `showcase` стає перевірочною, подія `ops.probe`. True — позначено зараз; уже була
    чи вітрини немає — False, нічого не записано."""
    number = Id("a", showcase)
    row = tx.execute(
        "UPDATE showcase SET probe = true WHERE id = %s AND NOT probe RETURNING id", (number.value,)
    ).fetchone()
    if row is None:
        return False
    append(tx, EventType.OPS_PROBE, showcase=number, refs=(number,))
    return True


def mark(showcase: str) -> bool:
    """`mark_tx` власною транзакцією."""
    with db.connect() as conn, db.transaction(conn) as tx:
        return mark_tx(tx, showcase)


def is_probe(showcase: str) -> bool:
    """Чи вітрина `showcase` перевірочна (немає — False)."""
    with db.connect() as conn:
        row = conn.execute("SELECT probe FROM showcase WHERE id = %s", (showcase,)).fetchone()
    return row is not None and row[0] is True


def _credential_ids() -> list[str]:
    found: list[str] = []
    for path in sorted((ROOT / ".cache" / "vn").glob("*/passkeys/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        credential = data.get("credential_id") if isinstance(data, dict) else None
        if isinstance(credential, str):
            found.append(credential)
    return found


@dataclass(frozen=True)
class Existing:
    """Підсумок `existing`: скільки вітрин за кожною ознакою (перша, що підійшла), скільки позначено зараз, скільки
    вже були позначені, і номери тих, що не розпізнано."""

    by_sign: dict[str, int]
    marked: int
    already: int
    unknown: list[str]


def existing() -> Existing:
    """Позначає наявні вітрини `vn` (див. опис модуля) однією транзакцією."""
    credentials = _credential_ids()
    with db.connect() as conn, db.transaction(conn) as tx:
        rows = tx.execute(
            "SELECT s.id, s.probe,"
            " EXISTS (SELECT 1 FROM token t JOIN client c ON c.id = t.client WHERE t.showcase = s.id"
            "  AND (c.redirect_uris::text ~ %s OR coalesce(c.cimd_url, '') ~ %s)),"
            " EXISTS (SELECT 1 FROM passkey p WHERE p.showcase = s.id AND p.credential_id = ANY(%s)),"
            " EXISTS (SELECT 1 FROM token t WHERE t.showcase = s.id AND t.kind = 'key')"
            "  AND NOT EXISTS (SELECT 1 FROM passkey p WHERE p.showcase = s.id AND p.backed_up IS TRUE)"
            "  AND EXISTS (SELECT 1 FROM showcase o JOIN token t ON t.showcase = o.id JOIN client c ON c.id = t.client"
            "   WHERE o.created_at <= s.created_at AND s.created_at - o.created_at <= %s"
            "   AND (c.redirect_uris::text ~ %s OR coalesce(c.cimd_url, '') ~ %s))"
            " FROM showcase s ORDER BY s.created_at",
            (_VN_PROGRAM, _VN_CIMD, credentials, CANARY_MUSE_GAP, _CANARY_PROGRAM, _CANARY_CIMD),
        ).fetchall()
        by_sign = {"vn-адреса": 0, "vn-ключ": 0, "canary-muse": 0}
        marked = already = 0
        unknown: list[str] = []
        for number, probe, program, key, muse in rows:
            sign = "vn-адреса" if program else "vn-ключ" if key else "canary-muse" if muse else None
            if sign is None:
                unknown.append(str(number))
                continue
            by_sign[sign] += 1
            if probe is True:
                already += 1
            elif mark_tx(tx, str(number)):
                marked += 1
    return Existing(by_sign, marked, already, unknown)
