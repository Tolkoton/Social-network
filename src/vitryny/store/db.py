"""З'єднання з базою: єдине місце в коді, де воно відкривається, і одна транзакція."""

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

import psycopg

from vitryny.base import config

CONNECT_TIMEOUT = 10


class DatabaseUnreachable(Exception):
    """База не відповіла. Текст — сталий, клас помилки й ХОСТ:ПОРТ/БАЗА; тексту psycopg немає: libpq цитує в ньому пароль."""


def address(url: str) -> str:
    """ХОСТ:ПОРТ/БАЗА без користувача й пароля, або чому адреси не видно."""
    if not url:
        return "адреси ще немає"
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return "адреса не розбирається"
    name = parts.path.lstrip("/")
    if not host or not port or not name:
        return "адреса неповна"
    return f"{host}:{port}/{name}"


def connect() -> psycopg.Connection[tuple[object, ...]]:
    """З'єднання з DATABASE_URL (config.load) в autocommit: transaction() тоді — справжня транзакція, а не savepoint.

    Порожня адреса — config.ConfigRefused; psycopg.Error при з'єднанні — DatabaseUnreachable без тексту psycopg.
    """
    url = config.load().database_url
    if not url:
        raise config.ConfigRefused("DATABASE_URL порожній")
    try:
        return psycopg.connect(url, autocommit=True, connect_timeout=CONNECT_TIMEOUT)
    except psycopg.Error as error:
        raise DatabaseUnreachable(f"база не відповіла: {type(error).__name__}, {address(url)}") from None


@contextmanager
def transaction(conn: psycopg.Connection[tuple[object, ...]]) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
    """Одна транзакція (conn.transaction()): вийшло без винятку — COMMIT, з винятком — ROLLBACK. Дає те саме з'єднання."""
    with conn.transaction():
        yield conn
