"""Міграції: файли store/migrations/NNNN_назва.sql, кожна один раз у своїй транзакції. Відкату немає — зміна будови — новий файл."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import psycopg

from vitryny.store.db import transaction

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
_FILE = re.compile(r"([0-9]{4})_([a-z0-9_]+)\.sql")

Connection = psycopg.Connection[tuple[object, ...]]


class MigrationRefused(Exception):
    """Файли міграцій чи записане в базі не годяться; нічого не застосовано."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path

    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def known() -> list[Migration]:
    """Файли міграцій за номером; назва не NNNN_назва.sql, пропуск чи повтор номера — MigrationRefused."""
    found: dict[int, Migration] = {}
    for path in sorted(MIGRATIONS.iterdir()):
        if path.suffix != ".sql":
            continue
        match = _FILE.fullmatch(path.name)
        if match is None:
            raise MigrationRefused(f"{path.name}: назва не NNNN_назва.sql")
        version = int(match.group(1))
        if version in found:
            raise MigrationRefused(f"номер {version:04d} двічі")
        found[version] = Migration(version, match.group(2), path)
    for expected, version in enumerate(sorted(found), start=1):
        if version != expected:
            raise MigrationRefused(f"пропущено номер {expected:04d}")
    return [found[version] for version in sorted(found)]


def _recorded(conn: Connection) -> dict[int, str]:
    """Записані в schema_migration номер → sha256; таблиці ще немає — порожньо."""
    exists = conn.execute("SELECT to_regclass('schema_migration') IS NOT NULL").fetchone()
    if exists is None or exists[0] is not True:
        return {}
    rows = conn.execute("SELECT version, sha256 FROM schema_migration ORDER BY version").fetchall()
    recorded: dict[int, str] = {}
    for version, sha256 in rows:
        if not isinstance(version, int) or not isinstance(sha256, str):
            raise MigrationRefused("у schema_migration рядок не того виду")
        recorded[version] = sha256
    return recorded


def applied(conn: Connection) -> list[int]:
    """Застосовані номери за зростанням; таблиці обліку ще немає — порожньо."""
    return sorted(_recorded(conn))


def ahead(conn: Connection) -> list[int]:
    """Застосовані номери, більші за найбільший номер файла: міграції картки в роботі, ще без коміту.

    Міграція лише додає (Docs/conventions.md), тож старіший код із ними працює; відмови на них немає.
    """
    top = max((migration.version for migration in known()), default=0)
    return [version for version in applied(conn) if version > top]


def changed(conn: Connection) -> list[int]:
    """Застосовані номери не більші за найбільший файл, чий файл після застосування змінено (sha256 інший) чи зник."""
    files = {migration.version: migration for migration in known()}
    top = max(files, default=0)
    return [
        version
        for version, sha256 in sorted(_recorded(conn).items())
        if version <= top and (version not in files or files[version].sha256() != sha256)
    ]


def apply(conn: Connection, then: Callable[[Connection, int], None] | None = None) -> list[int]:
    """Застосовує нові міграції за номером, кожну у своїй транзакції, і повертає їхні номери.

    У транзакції: SQL файла, рядок schema_migration(version, name, sha256, applied_at), далі then(tx, version).
    Застосований файл змінено чи він зник — MigrationRefused з номерами, нічого не застосовано. Застосовані
    понад найбільший файл (`ahead`) не відмова.
    """
    migrations = known()
    broken = changed(conn)
    if broken:
        raise MigrationRefused(f"змінено після застосування: {', '.join(f'{version:04d}' for version in broken)}")
    done = set(applied(conn))
    new: list[int] = []
    for migration in migrations:
        if migration.version in done:
            continue
        body = migration.path.read_bytes()
        with transaction(conn) as tx:
            tx.execute(body)
            tx.execute(
                "INSERT INTO schema_migration (version, name, sha256, applied_at) VALUES (%s, %s, %s, now())",
                (migration.version, migration.name, hashlib.sha256(body).hexdigest()),
            )
            if then is not None:
                then(tx, migration.version)
        new.append(migration.version)
    return new
