"""З'єднання з базою: єдине місце в коді, де воно відкривається, і одна транзакція."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

import psycopg
from google.auth.exceptions import GoogleAuthError
from google.cloud.sql.connector import Connector, IPTypes, RefreshStrategy
from google.cloud.sql.connector.exceptions import CloudSQLConnectionError

from vitryny.base import config
from vitryny.base import google as base_google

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
    """З'єднання з базою в autocommit: transaction() тоді — справжня транзакція, а не savepoint.

    Є DATABASE_URL (config.load) — psycopg за цією адресою: так `vn` ходить з `.env`. Немає — Cloud SQL Python
    Connector з IAM (CLOUDSQL_INSTANCE, DB_NAME, DB_IAM_USER, публічна IP): так ходить Cloud Run. Немає ні DATABASE_URL,
    ні DB_IAM_USER — config.ConfigRefused. Помилка з'єднання — DatabaseUnreachable без тексту psycopg.
    """
    settings = config.load()
    if settings.database_url:
        url = settings.database_url
        try:
            return psycopg.connect(url, autocommit=True, connect_timeout=CONNECT_TIMEOUT)
        except psycopg.Error as error:
            raise DatabaseUnreachable(f"база не відповіла: {type(error).__name__}, {address(url)}") from None
    if not settings.db_iam_user:
        raise config.ConfigRefused("DATABASE_URL і DB_IAM_USER порожні")
    if not settings.cloudsql_instance or not settings.db_name:
        raise config.ConfigRefused("CLOUDSQL_INSTANCE чи DB_NAME порожній")
    where = f"{settings.cloudsql_instance}/{settings.db_name}"
    try:
        conn: psycopg.Connection[tuple[object, ...]] = _connector(settings).connect(
            settings.cloudsql_instance,
            "psycopg",
            user=settings.db_iam_user,
            db=settings.db_name,
            enable_iam_auth=True,
            ip_type=IPTypes.PUBLIC,
            autocommit=True,
            timeout=CONNECT_TIMEOUT,
        )
    except (psycopg.Error, GoogleAuthError, CloudSQLConnectionError, OSError) as error:
        raise DatabaseUnreachable(f"база не відповіла: {type(error).__name__}, {where}") from None
    return conn


_connector_lock = threading.Lock()
_connector_instance: Connector | None = None


def _connector(settings: config.Settings) -> Connector:
    """Один Connector на процес (lazy refresh: Cloud Run між запитами не дає CPU фоновому оновленню)."""
    global _connector_instance
    with _connector_lock:
        if _connector_instance is None:
            _connector_instance = Connector(
                credentials=base_google.credentials(settings), refresh_strategy=RefreshStrategy.LAZY
            )
        return _connector_instance


@contextmanager
def transaction(conn: psycopg.Connection[tuple[object, ...]]) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
    """Одна транзакція (conn.transaction()): вийшло без винятку — COMMIT, з винятком — ROLLBACK. Дає те саме з'єднання."""
    with conn.transaction():
        yield conn
