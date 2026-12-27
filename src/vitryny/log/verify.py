"""Перевірка ланцюжка журналу: кожен рядок за `seq` перераховано й звірено з попереднім."""

from dataclasses import dataclass
from datetime import datetime

import psycopg

from vitryny.log.append import GENESIS, row_hash

Connection = psycopg.Connection[tuple[object, ...]]


@dataclass(frozen=True)
class Report:
    rows: int  # усі рядки журналу
    broken: int | None  # перший зламаний seq; None — ланцюжок цілий


def verify(conn: Connection) -> Report:
    """Іде всіма рядками за `seq`: номер підряд від 1, `prev` — `hash` попереднього, `hash` перераховується той самий."""
    rows = 0
    broken: int | None = None
    expected_seq, expected_prev = 1, GENESIS
    with conn.cursor() as cursor:
        cursor.execute("SELECT seq, at, type, showcase, refs, codes, nums, prev, hash FROM event ORDER BY seq")
        for seq, at, type, showcase, refs, codes, nums, prev, digest in cursor:
            rows += 1
            if broken is not None:
                continue
            if not isinstance(seq, int):
                broken = expected_seq
                continue
            if (
                seq != expected_seq
                or prev != expected_prev
                or not isinstance(digest, str)
                or not _same(seq, at, type, showcase, refs, codes, nums, prev, digest)
            ):
                broken = seq
                continue
            expected_seq, expected_prev = seq + 1, digest
    return Report(rows, broken)


def _same(
    seq: int,
    at: object,
    type: object,
    showcase: object,
    refs: object,
    codes: object,
    nums: object,
    prev: object,
    digest: object,
) -> bool:
    """Рядок того виду, що пише append, і його hash перераховується в записаний."""
    if not isinstance(at, datetime) or not isinstance(type, str) or not (showcase is None or isinstance(showcase, str)):
        return False
    if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
        return False
    if not isinstance(codes, list) or not all(isinstance(code, str) for code in codes):
        return False
    if not isinstance(nums, dict) or not all(isinstance(value, int) for value in nums.values()):
        return False
    if not isinstance(prev, str) or not isinstance(digest, str):
        return False
    return row_hash(seq, at, type, showcase, refs, codes, nums, prev) == digest
