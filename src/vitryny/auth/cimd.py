"""CIMD: `client_id` — адреса документа програми (MCP 2026-07-28, «Client ID Metadata Documents»).

`resolve`: адреса — https з хостом і шляхом, без користувача, порту поза 1–65535, рядка запиту, фрагмента й
сегментів `.` і `..`, до 512 знаків; http на 127.0.0.1 чи localhost — лише коли сам `BASE_URL` локальний.
Ім'я хоста сервер розв'язує сам; хоч одна адреса не публічна (приватні, локальні, службові, multicast) —
відмова. З'єднання йде на ту саму розв'язану адресу (`Host` і SNI — ім'я з `client_id`), тож друге
розв'язання імені нічого не підмінить. GET через httpx без переходів, усе разом до 5 секунд, тіло до 64 КБ,
лише 200 і `application/json`.

Документ: об'єкт JSON, `client_id` точно дорівнює адресі, `redirect_uris` — 1–5 адрес за правилами DCR
(`auth/register.py: valid_redirect`) і серед них та, що в запиті (`same_redirect`: на 127.0.0.1 і localhost
порт будь-який, RFC 8252, 7.3), `token_endpoint_auth_method` = `none`,
`client_name` (може не бути) — 1–100 знаків. Інші поля пропускає мовчки.

Програма — рядок `client` kind `cimd` з номером k-…: `cimd_url` — адреса, `name` і `redirect_uris` — з
документа, `fetched_at` — коли прочитано. Збереженому більше доби — документ читається знову й рядок
оновлюється. Перший запис — подія `client.registered` з видом `cimd` (у журнал іде лише k-). Будь-що не так —
`Refusal` `invalid_client` без переходу (сторінка «Програму не впізнано»). `host` — хост адреси документа для
сторінки входу.

`program`: k-… для `client_id` у `/token` — номер DCR-програми чи адреса збереженої CIMD-програми; без
читання документа.
"""

import ipaddress
import json
import re
import socket
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx

from vitryny.auth.refusal import Refusal
from vitryny.auth.register import NAME_MAX, REDIRECTS_MAX, same_redirect, valid_redirect
from vitryny.base import config, ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Id
from vitryny.store import db

URL_MAX = 512
DOCUMENT_MAX = 65536  # байтів
FETCH_SECONDS = 5.0  # усе читання документа: з'єднання, відповідь і тіло
FRESH = timedelta(days=1)  # скільки збережений документ годиться без нового читання
_KIND = "cimd"
_ACTIVE = "active"
_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
_MEDIA = "application/json"
_HOST = re.compile(r"[A-Za-z0-9.-]{1,253}")


@dataclass(frozen=True)
class Client:
    """Програма CIMD: номер k-…, назва з документа (чужий текст — лише для сторінки людини) і адреси повернення."""

    id: str
    name: str | None
    redirect_uris: tuple[str, ...]


@dataclass(frozen=True)
class _Address:
    """Адреса документа, розібрана й перевірена: куди з'єднуватися і що сказати в `Host`."""

    scheme: str
    host: str
    port: int
    target: str
    loopback: bool


@dataclass(frozen=True)
class _Stored:
    client: Client
    active: bool
    fetched_at: datetime | None


def resolve(client_id: str, redirect_uri: str) -> Client | Refusal:
    """Програма CIMD для `client_id`: збережена (до доби) чи щойно прочитана й записана; інакше `Refusal`."""
    refused = Refusal(Fixed("oauth.error.invalid_client"))
    address = _address(client_id)
    if address is None:
        return refused
    stored = _stored(client_id)
    if stored is not None and not stored.active:
        return refused
    now = datetime.now(UTC)
    if stored is not None and stored.fetched_at is not None and stored.fetched_at > now - FRESH:
        client: Client | None = stored.client
    else:
        read = _document(_fetch(address), client_id)
        if read is None:
            return refused
        client = _keep(client_id, read, now, None if stored is None else stored.client.id)
    if client is None or not any(same_redirect(uri, redirect_uri) for uri in client.redirect_uris):
        return refused
    return client


def host(client_id: str) -> str | None:
    """Хост адреси документа (для сторінки людини: «Адреса програми»); не розбирається — None."""
    address = _address(client_id)
    return None if address is None else address.host.lower()


def program(client_id: str) -> str | None:
    """k-… активної програми для `client_id` з `/token`: номер DCR чи адреса збереженої CIMD; інакше None."""
    try:
        number: str | None = ids.parse("k", client_id)
    except ValueError:
        number = None
    with db.connect() as conn:
        if number is not None:
            row = conn.execute(
                "SELECT id FROM client WHERE id = %s AND cimd_url IS NULL AND state = %s", (number, _ACTIVE)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id FROM client WHERE cimd_url = %s AND kind = %s AND state = %s", (client_id, _KIND, _ACTIVE)
            ).fetchone()
    return None if row is None else str(row[0])


def _address(client_id: str) -> _Address | None:
    """Розбір адреси документа; не годиться — None."""
    if not isinstance(client_id, str) or not client_id.isascii() or len(client_id) > URL_MAX:
        return None
    if any(ch in client_id for ch in "?#\\") or any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in client_id):
        return None
    try:
        parts = urlsplit(client_id)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if host is None or (_HOST.fullmatch(host) is None and not _is_ip(host)) or port == 0:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    segments = parts.path.split("/")
    if not parts.path.startswith("/") or parts.path == "/" or any(seg in (".", "..") for seg in segments):
        return None
    loopback = host in _LOOPBACK
    if parts.scheme == "https":
        return _Address("https", host, port or 443, parts.path, False)
    if parts.scheme == "http" and loopback and _local() and port is not None:
        return _Address("http", host, port, parts.path, True)
    return None


def _local() -> bool:
    """Чи сам сервер локальний: BASE_URL — http://localhost:ПОРТ чи http://127.0.0.1:ПОРТ (інших http config не пускає)."""
    return config.load().base_url.startswith("http://")


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Публічна адреса: не приватна, не локальна, не службова й не multicast (IPv4 в IPv6 — як IPv4)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _connect_to(address: _Address) -> str | None:
    """Розв'язана адреса, на яку з'єднуватися; хоч одна адреса імені не публічна (крім дозволеного loopback) — None."""
    if address.loopback:
        return "127.0.0.1"
    try:
        found = socket.getaddrinfo(address.host, address.port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None
    ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for _, _, _, _, sockaddr in found:
        try:
            ips.append(ipaddress.ip_address(sockaddr[0]))
        except ValueError:
            return None
    if not ips or not all(_public(ip) for ip in ips):
        return None
    first = ips[0]
    return f"[{first}]" if isinstance(first, ipaddress.IPv6Address) else str(first)


def _fetch(address: _Address) -> bytes | None:
    """Тіло документа: GET на розв'язану адресу без переходів, до 5 секунд разом, до 64 КБ, лише 200 і JSON."""
    deadline = time.monotonic() + FETCH_SECONDS
    ip = _connect_to(address)
    if ip is None:
        return None
    default = 443 if address.scheme == "https" else 80
    host = address.host if address.port == default else f"{address.host}:{address.port}"
    extensions = {"sni_hostname": address.host} if address.scheme == "https" else {}
    body = bytearray()
    try:
        with (
            httpx.Client(follow_redirects=False, trust_env=False, timeout=FETCH_SECONDS) as client,
            client.stream(
                "GET",
                f"{address.scheme}://{ip}:{address.port}{address.target}",
                headers={"Host": host, "Accept": _MEDIA, "Accept-Encoding": "identity"},
                extensions=extensions,
            ) as response,
        ):
            media = response.headers.get("content-type", "").split(";")[0].strip().lower()
            encoding = response.headers.get("content-encoding", "identity").strip().lower()
            if response.status_code != 200 or media != _MEDIA or encoding != "identity":
                return None
            for chunk in response.iter_raw():
                body.extend(chunk)
                if len(body) > DOCUMENT_MAX or time.monotonic() > deadline:
                    return None
    except (httpx.HTTPError, OSError, ValueError):
        return None
    return bytes(body) if time.monotonic() <= deadline else None


def _document(body: bytes | None, client_id: str) -> tuple[str | None, tuple[str, ...]] | None:
    """Назва й адреси повернення з документа; документ не годиться — None."""
    if body is None:
        return None
    try:
        message = json.loads(body, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return None
    if not isinstance(message, dict) or message.get("client_id") != client_id:
        return None
    if message.get("token_endpoint_auth_method") != Fixed("oauth.auth_method.none").text:
        return None
    name = message.get("client_name")
    if name is not None and (not isinstance(name, str) or not 1 <= len(name) <= NAME_MAX):
        return None
    uris = message.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= REDIRECTS_MAX or not all(valid_redirect(u) for u in uris):
        return None
    return name, tuple(str(uri) for uri in uris)


def _stored(client_id: str) -> _Stored | None:
    """Збережена програма CIMD з цією адресою; немає — None."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name, redirect_uris, state, fetched_at FROM client WHERE cimd_url = %s AND kind = %s",
            (client_id, _KIND),
        ).fetchone()
    if row is None:
        return None
    return _row(row)


def _row(row: tuple[object, ...]) -> _Stored:
    number, name, uris, state, fetched_at = row
    listed = uris if isinstance(uris, list) else []
    client = Client(
        str(number), name if isinstance(name, str) else None, tuple(uri for uri in listed if isinstance(uri, str))
    )
    return _Stored(client, state == _ACTIVE, fetched_at if isinstance(fetched_at, datetime) else None)


def _keep(client_id: str, read: tuple[str | None, tuple[str, ...]], now: datetime, known: str | None) -> Client | None:
    """Записує прочитаний документ: новий рядок з подією `client.registered` (cimd) чи оновлений наявний."""
    name, uris = read
    with db.connect() as conn, db.transaction(conn) as tx:
        if known is not None:
            moved = tx.execute(
                "UPDATE client SET name = %s, redirect_uris = %s, fetched_at = %s WHERE id = %s AND state = %s",
                (name, list(uris), now, known, _ACTIVE),
            ).rowcount
            return Client(known, name, uris) if moved == 1 else None
        number = ids.new("k")
        inserted = tx.execute(
            "INSERT INTO client (id, kind, name, redirect_uris, cimd_url, state, created_at, fetched_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (cimd_url) WHERE cimd_url IS NOT NULL DO NOTHING RETURNING id",
            (number, _KIND, name, list(uris), client_id, _ACTIVE, now, now),
        ).fetchone()
        if inserted is not None:
            append(tx, EventType.CLIENT_REGISTERED, refs=(Id("k", number),), codes=(Code(_KIND),))
            return Client(number, name, uris)
    # Інший запит записав ту саму адресу щойно: беремо його рядок.
    stored = _stored(client_id)
    return stored.client if stored is not None and stored.active else None


def _no_constant(_: str) -> object:
    # NaN та Infinity — не JSON (RFC 8259); json.loads без цього їх приймає.
    raise ValueError("не JSON")
