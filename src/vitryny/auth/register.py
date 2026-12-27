"""Реєстрація програми agent, RFC 7591 (DCR — для програм, що не вміють CIMD).

Приймає `client_name`, `redirect_uris`, `grant_types`, `response_types`, `token_endpoint_auth_method`; інші поля RFC
пропускає мовчки — не зберігає й не повертає. Програма без секрету: метод входу на token — завжди `none`
(RFC 7591, розділ 3.2.1, дозволяє серверу замінити запитане). Назва й адреси — рядки програми: лягають лише
в `client`; у журнал іде тільки `k-` і вид `dcr`. Відповідь — значення сервера і `redirect_uris` як `Echo`
(RFC 7591 велить їх повернути, клієнти MCP SDK без них реєстрацію відкидають). Назви відповідь не має.
Відмова — 400 `{"error": КОД}` без `error_description`.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from vitryny.base import ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Echo, EchoForm, EchoRefused, Id, Num
from vitryny.store import db

NAME_MAX = 100
REDIRECTS_MAX = 5
REDIRECT_MAX = 512
_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
_GRANT_TYPES = {
    "authorization_code": "oauth.grant_type.authorization_code",
    "refresh_token": "oauth.grant_type.refresh_token",
}
_RESPONSE_TYPES = {"code": "oauth.response_type.code"}
_KIND = "dcr"
_STATE = "active"
_SECONDS_HI = 2**53 - 1


@dataclass(frozen=True)
class Answer:
    status: int
    record: Value


class _Refused(Exception):
    def __init__(self, key: str) -> None:
        self.key = key


def register(body: bytes) -> Answer:
    """Розбирає тіло, записує програму й подію `client.registered` в одній транзакції; 201 чи 400."""
    try:
        name, redirects = _read(body)
    except _Refused as refused:
        return Answer(400, {"error": Fixed(refused.key)})
    client_id = ids.new("k")
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        tx.execute(
            "INSERT INTO client (id, kind, name, redirect_uris, cimd_url, state, created_at)"
            " VALUES (%s, %s, %s, %s, NULL, %s, %s)",
            (client_id, _KIND, name, [echo.value for echo in redirects], _STATE, now),
        )
        append(tx, EventType.CLIENT_REGISTERED, refs=(Id("k", client_id),), codes=(Code(_KIND),))
    return Answer(
        201,
        {
            "client_id": Id("k", client_id),
            "client_id_issued_at": Num(int(now.timestamp()), 0, _SECONDS_HI),
            "redirect_uris": redirects,
            "grant_types": tuple(Fixed(key) for key in _GRANT_TYPES.values()),
            "response_types": tuple(Fixed(key) for key in _RESPONSE_TYPES.values()),
            "token_endpoint_auth_method": Fixed("oauth.auth_method.none"),
        },
    )


def _read(body: bytes) -> tuple[str | None, tuple[Echo, ...]]:
    """Назва (чи None) і адреси як `Echo`; не годиться — _Refused з ключем коду RFC 7591."""
    try:
        message = json.loads(body, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise _Refused("oauth.error.invalid_client_metadata") from None
    if not isinstance(message, dict):
        raise _Refused("oauth.error.invalid_client_metadata")
    name = message.get("client_name")
    if name is not None and (not isinstance(name, str) or not 1 <= len(name) <= NAME_MAX):
        raise _Refused("oauth.error.invalid_client_metadata")
    _only(message.get("grant_types"), _GRANT_TYPES)
    _only(message.get("response_types"), _RESPONSE_TYPES)
    uris = message.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= REDIRECTS_MAX:
        raise _Refused("oauth.error.invalid_redirect_uri")
    return name, tuple(_redirect(uri) for uri in uris)


def _only(value: object, allowed: dict[str, str]) -> None:
    """Немає — гаразд; інакше список рядків лише з тих, що сервер підтримує."""
    if value is None:
        return
    if not isinstance(value, list) or not all(isinstance(item, str) and item in allowed for item in value):
        raise _Refused("oauth.error.invalid_client_metadata")


def valid_redirect(uri: object) -> bool:
    """Чи годиться адреса повернення за тими самими правилами, що в реєстрації (`auth/cimd.py` — для документа)."""
    try:
        _redirect(uri)
    except _Refused:
        return False
    return True


def same_redirect(registered: str, requested: str) -> bool:
    """Адреса запиту — та, що в реєстрації чи документі: точно така сама, або обидві http на тому самому хості
    127.0.0.1 чи localhost з тим самим шляхом і запитом, а порт будь-який (RFC 8252, 7.3: програма на пристрої
    бере вільний порт щоразу; у зареєстрованій порту може не бути). `/token` порівнює точно (адреса з коду)."""
    if registered == requested:
        return True
    try:
        first, second = urlsplit(registered), urlsplit(requested)
        _ = first.port, second.port
    except ValueError:
        return False
    if first.scheme != "http" or second.scheme != "http":
        return False
    host = first.hostname
    if host not in _LOOPBACK or second.hostname != host or first.netloc.partition(":")[0] != host:
        return False
    if second.netloc.partition(":")[0] != host:
        return False
    return (first.path, first.query, first.fragment) == (second.path, second.query, second.fragment)


def _redirect(uri: object) -> Echo:
    """https з хостом або http на 127.0.0.1 чи localhost; без фрагмента й користувача; до 512 знаків."""
    if not isinstance(uri, str) or len(uri) > REDIRECT_MAX:
        raise _Refused("oauth.error.invalid_redirect_uri")
    try:
        echo = Echo(uri, EchoForm.REDIRECT_URI)
        parts = urlsplit(uri)
        host = parts.hostname
        _ = parts.port
    except (EchoRefused, ValueError):
        raise _Refused("oauth.error.invalid_redirect_uri") from None
    if parts.fragment or "#" in uri or parts.username is not None or not host:
        raise _Refused("oauth.error.invalid_redirect_uri")
    if parts.scheme == "https" or (parts.scheme == "http" and host in _LOOPBACK):
        return echo
    raise _Refused("oauth.error.invalid_redirect_uri")


def _no_constant(_: str) -> object:
    # NaN та Infinity — не JSON (RFC 8259); json.loads без цього їх приймає.
    raise ValueError("не JSON")
