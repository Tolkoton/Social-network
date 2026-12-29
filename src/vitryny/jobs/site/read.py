"""Що читає будівник сайту (картка 65): лише схема `pub` — те, що бачить будь-який agent.

`snapshot(conn)` — одна транзакція `REPEATABLE READ READ ONLY` з `SET LOCAL search_path TO pub`: `card`,
`human_text` і `code` у коді продукту (`human/member.py: member_text`, `vocab.label`) тоді — views `pub`, а не таблиці
`public`. Схема `site` — лише з назвою (`site.page`, `site.run`). `private_tables(tx)` — скільки таблиць `public`
поточна роль може читати (`has_table_privilege`): у `vitryny-pub` має бути 0 (`run.py` інакше — `exposed`).
"""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]


@contextmanager
def snapshot(conn: Connection) -> Iterator[Connection]:
    """Знімок `pub`: одна транзакція лише для читання, `search_path` — `pub`."""
    with db.transaction(conn) as tx:
        tx.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        tx.execute("SET LOCAL search_path TO pub")
        yield tx


def private_tables(tx: Connection) -> int:
    """Скільки таблиць схеми `public` поточна роль може читати."""
    row = tx.execute(
        "SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm')"
        " AND pg_catalog.has_table_privilege(c.oid, 'SELECT')"
    ).fetchone()
    count = row[0] if row is not None else 0
    return count if isinstance(count, int) else 0
