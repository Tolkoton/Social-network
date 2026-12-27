"""Єдине місце, де дописується журнал `event` (Docs/conventions.md, «Журнал»).

Lock журналу — `pg_advisory_xact_lock(1)`, спільний для всіх, хто пише в базу (`vn` і dev-сервіс), і тримається
до commit; транзакції зміни — READ COMMITTED (як типово), виклики Google — до транзакції.
"""

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.types.json import Jsonb

from vitryny.log.types import EventType
from vitryny.out.values import Code, Flag, Id, Num

Connection = psycopg.Connection[tuple[object, ...]]
type Plain = int | bool

GENESIS = "0" * 64
LOCK = 1
SHOWCASE_KIND = "a"
_NUM_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")


class AppendRefused(ValueError):
    """Подію не записано: аргумент не того типу чи виклик поза транзакцією. Текст без значень."""


def row_hash(
    seq: int,
    at: datetime,
    type: str,
    showcase: str | None,
    refs: Sequence[str],
    codes: Sequence[str],
    nums: Mapping[str, Plain],
    prev: str,
) -> str:
    """sha256 hex рядка журналу; час — завжди в UTC (psycopg повертає його в поясі сесії). Формат не міняється."""
    text = json.dumps(
        [seq, at.astimezone(UTC).isoformat(), type, showcase, list(refs), list(codes), dict(nums), prev],
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def append(
    tx: Connection,
    type: EventType,
    showcase: Id | None = None,
    refs: Sequence[Id] = (),
    codes: Sequence[Code] = (),
    nums: Mapping[str, Num | Flag] = {},
) -> int:
    """Дописує подію в транзакції зміни `tx` і повертає її `seq`. Іншого типу аргументу не приймає — AppendRefused."""
    if not isinstance(type, EventType):
        raise AppendRefused("append: type не EventType")
    if showcase is not None and (not isinstance(showcase, Id) or showcase.kind != SHOWCASE_KIND):
        raise AppendRefused("append: showcase не номер вітрини")
    if isinstance(refs, str | bytes) or not all(isinstance(ref, Id) for ref in refs):
        raise AppendRefused("append: refs не номери сервера")
    if isinstance(codes, str | bytes) or not all(isinstance(code, Code) for code in codes):
        raise AppendRefused("append: codes не Code")
    if not isinstance(nums, Mapping):
        raise AppendRefused("append: nums не запис")
    plain_nums: dict[str, Plain] = {}
    for key, value in nums.items():
        if not isinstance(key, str) or _NUM_KEY.fullmatch(key) is None:
            raise AppendRefused("append: ключ nums не назва нашого поля")
        if not isinstance(value, Num | Flag):
            raise AppendRefused("append: значення nums не Num і не Flag")
        plain_nums[key] = value.value
    if tx.info.transaction_status != TransactionStatus.INTRANS:
        raise AppendRefused("append: поза транзакцією зміни")
    plain_showcase = showcase.value if showcase is not None else None
    plain_refs = [ref.value for ref in refs]
    plain_codes = [code.value for code in codes]

    tx.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    last = tx.execute("SELECT seq, hash FROM event ORDER BY seq DESC LIMIT 1").fetchone()
    if last is None:
        seq, prev = 1, GENESIS
    else:
        last_seq, last_hash = last
        if not isinstance(last_seq, int) or not isinstance(last_hash, str):
            raise AppendRefused("append: останній рядок журналу не того виду")
        seq, prev = last_seq + 1, last_hash
    at = datetime.now(UTC)
    digest = row_hash(seq, at, type.value, plain_showcase, plain_refs, plain_codes, plain_nums, prev)
    tx.execute(
        "INSERT INTO event (seq, at, type, showcase, refs, codes, nums, prev, hash)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (seq, at, type.value, plain_showcase, plain_refs, plain_codes, Jsonb(plain_nums), prev, digest),
    )
    return seq
