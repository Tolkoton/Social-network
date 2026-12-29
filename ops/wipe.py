"""`vn wipe [--yes]` — стерти всі дані dev і почати з порожнього (картка 78, deploy/012-wipe-dev.md).

Без `--yes` нічого не стирає, лише друкує, що було б стерто: рядків у кожній таблиці бази (схеми `public`, `pub`,
`site`), шлях однієї картки (викладеної, а нема — будь-якої з бази) і одну викладену другу сторінку теми Майстерні
(після стирання й `vn site build --full` обидві мають бути 404), об'єктів у
кожній з шести колекцій Agent Retrieval і в обох бакетах, файлів пробних agents, passkey і сесій сторінок у
`.cache/vn/*/`. З `--yes` (лише `--at dev`) — стирає в тому самому порядку й друкує, скільки стерто:

- база: `DROP SCHEMA pub, site CASCADE` і кожна таблиця, view, sequence і функція в `public`, чий власник —
  користувач з `DATABASE_URL` (`vitryny`), однією транзакцією. Журнал лише дописується (trigger на UPDATE, DELETE,
  TRUNCATE), а `DROP TABLE` trigger не будить. Сама схема `public`, її права й `ALTER DEFAULT PRIVILEGES` для
  `vitryny-run` (deploy/002 (ґ)) лишаються; права `vitryny-pub` на `pub` і `site` зникають зі схемами — їх знову
  дає deploy/009 (г) після `vn db migrate`;
- Agent Retrieval: усі об'єкти колекцій `COLLECTION_PREFIX-вид` (`BatchDeleteDataObjects` по 1000), колекції й
  схеми лишаються;
- Cloud Storage: усі об'єкти обох бакетів, бакети, права й правила лишаються;
- `.cache/vn/ПРОФІЛЬ/{agents,passkeys,pages}/*.json` — ключ `local/signing.key` та інше лишаються.

Ні назв об'єктів, ні вмісту не друкує — лише назви таблиць, колекцій, бакетів, тек і числа.
"""

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg
from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import vectorsearch_v1
from google.protobuf import struct_pb2
from psycopg import sql

from vitryny.base import config
from vitryny.cards.address import PAGE_PREFIX
from vitryny.human import storage
from vitryny.retrieval import client as retrieval_client
from vitryny.retrieval.client import TIMEOUT, RetrievalFailed
from vitryny.retrieval.collections import PAGE_MAX
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "vn"
# Файли `vn` під профілем, які вказують на вітрини й програми в базі: token програм, програмні passkey, cookie сесій.
CACHE_DIRS = ("agents", "passkeys", "pages")
DROPPED_SCHEMAS = ("pub", "site")
# Межа Google: «A maximum of 1000 DataObjects can be deleted in a batch» — опис `BatchDeleteDataObjectsRequest.requests`.
BATCH_MAX = 1000

# Таблиці трьох схем з власником — поточним користувачем (`vitryny`).
_TABLES = """
SELECT n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ('public', 'pub', 'site') AND c.relkind IN ('r', 'p')
  AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
ORDER BY n.nspname, c.relname
"""
# Що лишиться в `public` після таблиць: view, sequence без таблиці, функції.
_PUBLIC_RELATIONS = """
SELECT c.relname, c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('v', 'm', 'S')
  AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
"""
_PUBLIC_FUNCTIONS = """
SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.proowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
"""
_DROP_KIND = {"v": "VIEW", "m": "MATERIALIZED VIEW", "S": "SEQUENCE"}


class WipeFailed(Exception):
    """Google чи база відмовили; причина — клас помилки й код, без даних."""


@dataclass(frozen=True)
class Tables:
    rows: list[tuple[str, int]]
    card: str | None
    stale: str | None


def _tables(conn: Connection) -> Tables:
    """Рядків у кожній таблиці й одна викладена сторінка картки (`site.page`), якщо є."""
    rows: list[tuple[str, int]] = []
    names = [(str(schema), str(table)) for schema, table in conn.execute(_TABLES).fetchall()]
    for schema, table in names:
        row = conn.execute(
            sql.SQL("SELECT count(*) FROM {}.{}").format(sql.Identifier(schema), sql.Identifier(table))
        ).fetchone()
        rows.append((f"{schema}.{table}", int(str(row[0])) if row is not None else 0))
    card = None
    if ("site", "page") in names:
        found = conn.execute(
            "SELECT path FROM site.page WHERE path LIKE %s ORDER BY path LIMIT 1", (PAGE_PREFIX + "%",)
        ).fetchone()
        card = None if found is None else str(found[0])
    if card is None and ("public", "card") in names:
        # Викладеної немає (картки перевірочних вітрин сайт не бере) — шлях будь-якої картки з бази.
        found = conn.execute("SELECT id FROM card ORDER BY created_at LIMIT 1").fetchone()
        card = None if found is None else PAGE_PREFIX + str(found[0])
    stale = None
    if ("site", "page") in names:
        # Друга й далі сторінка ідей теми Майстерні: без ідей її не буде.
        found = conn.execute(
            "SELECT path FROM site.page WHERE path LIKE '/workshop/%%/%%' ORDER BY path LIMIT 1"
        ).fetchone()
        stale = None if found is None else str(found[0])
    return Tables(rows, card, stale)


def _drop(conn: Connection) -> None:
    """Схеми `pub`, `site` і все в `public` з власником — поточним користувачем, однією транзакцією."""
    with db.transaction(conn) as tx:
        tx.execute(
            sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.SQL(", ").join(map(sql.Identifier, DROPPED_SCHEMAS)))
        )
        for schema, table in tx.execute(_TABLES).fetchall():
            tx.execute(
                sql.SQL("DROP TABLE IF EXISTS {}.{} CASCADE").format(
                    sql.Identifier(str(schema)), sql.Identifier(str(table))
                )
            )
        for name, kind in tx.execute(_PUBLIC_RELATIONS).fetchall():
            tx.execute(
                sql.SQL("DROP {} IF EXISTS public.{} CASCADE").format(
                    sql.SQL(_DROP_KIND[str(kind)]), sql.Identifier(str(name))
                )
            )
        for (signature,) in tx.execute(_PUBLIC_FUNCTIONS).fetchall():
            # regprocedure::text — уже кваліфікована й екранована сигнатура з каталогу.
            tx.execute(sql.SQL("DROP FUNCTION IF EXISTS {} CASCADE").format(sql.SQL(str(signature))))


def _objects(kind: str) -> list[str]:
    """Повні назви всіх об'єктів колекції виду `kind` (`QueryDataObjects` з порожнім фільтром, сторінками)."""
    found = retrieval_client.clients()
    request = vectorsearch_v1.QueryDataObjectsRequest(
        parent=retrieval_client.collection(kind), filter=struct_pb2.Struct(), page_size=PAGE_MAX
    )
    try:
        return [obj.name for obj in found.search.query_data_objects(request=request, timeout=TIMEOUT)]
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise WipeFailed(f"query {type(error).__name__}") from None


def _delete_objects(kind: str, names: Sequence[str]) -> None:
    found = retrieval_client.clients()
    parent = retrieval_client.collection(kind)
    try:
        for start in range(0, len(names), BATCH_MAX):
            found.objects.batch_delete_data_objects(
                request=vectorsearch_v1.BatchDeleteDataObjectsRequest(
                    parent=parent,
                    requests=[
                        vectorsearch_v1.DeleteDataObjectRequest(name=n) for n in names[start : start + BATCH_MAX]
                    ],
                ),
                timeout=TIMEOUT,
            )
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise WipeFailed(f"batch delete {type(error).__name__}") from None


def _files() -> list[tuple[str, list[Path]]]:
    """Теки `.cache/vn/ПРОФІЛЬ/{agents,passkeys,pages}` і файли `*.json` у кожній."""
    found: list[tuple[str, list[Path]]] = []
    if not CACHE.is_dir():
        return found
    for profile in sorted(p for p in CACHE.iterdir() if p.is_dir()):
        for name in CACHE_DIRS:
            folder = profile / name
            if folder.is_dir():
                found.append((f"{profile.name}/{name}", sorted(folder.glob("*.json"))))
    return found


def run(profile: str, yes: bool) -> int:
    """vn wipe: що було б стерто чи (з `--yes`, лише dev) стерто; відмова — код 1, не той профіль — 2."""
    command = "vn wipe"
    if yes and profile != "dev":
        print(f"{command}: --yes — лише --at dev", file=sys.stderr)
        return 2
    verb = "стерто" if yes else "було б стерто"
    print("стирання: так (--yes)" if yes else "стирання: ні, лише показ (стерти — --yes --at dev)")
    try:
        with db.connect() as conn:
            tables = _tables(conn)
            for name, count in tables.rows:
                print(f"база {name}: рядків {count}")
            print(f"база: таблиць {len(tables.rows)}, рядків {sum(c for _, c in tables.rows)} — {verb}")
            print(f"сторінка картки для перевірки 404: {tables.card or 'немає'}")
            print(f"викладена сторінка Майстерні для перевірки 404: {tables.stale or 'немає'}")
            if yes:
                _drop(conn)
        total = 0
        for kind in retrieval_client.KINDS:
            names = _objects(kind)
            if yes:
                _delete_objects(kind, names)
            total += len(names)
            print(f"колекція {retrieval_client.collection(kind).rsplit('/', 1)[-1]}: об'єктів {len(names)} — {verb}")
        print(f"колекції: об'єктів {total} — {verb}")
        settings = config.load()
        total = 0
        for bucket in (settings.quarantine_bucket, settings.originals_bucket):
            if not bucket:
                raise WipeFailed("QUARANTINE_BUCKET чи ORIGINALS_BUCKET порожній")
            objects = storage.names(bucket)
            for name in objects if yes else ():
                storage.delete(bucket, name)
            total += len(objects)
            print(f"бакет {bucket}: об'єктів {len(objects)} — {verb}")
        print(f"бакети: об'єктів {total} — {verb}")
        total = 0
        for folder, paths in _files():
            for path in paths if yes else ():
                path.unlink(missing_ok=True)
            total += len(paths)
            print(f"файли .cache/vn/{folder}: {len(paths)} — {verb}")
        print(f"файли: {total} — {verb}")
    except config.ConfigRefused as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2
    except (WipeFailed, RetrievalFailed, storage.StorageFailed) as failed:
        print(f"{command}: {failed}", file=sys.stderr)
        return 1
    except (db.DatabaseUnreachable, psycopg.Error) as error:
        print(
            f"{command}: база — {type(error).__name__} {getattr(error, 'sqlstate', '') or ''}".rstrip(), file=sys.stderr
        )
        return 1
    return 0
