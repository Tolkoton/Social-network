"""`POST /token` (RFC 6749, розділи 4.1.3 і 6, з PKCE RFC 7636 і `resource` RFC 8707) і перевірка Bearer для `/mcp`.

`exchange`: форма `application/x-www-form-urlencoded`, кожне поле — не більше разу (RFC 6749, розділ 3.2), інші
поля пропускає мовчки. `grant_type=authorization_code` — потрібні `code`, `redirect_uri`, `client_id`,
`code_verifier` (`client_id` — номер k-… програми DCR чи адреса документа збереженої програми CIMD,
`auth/cimd.py: program`): код одноразовий (його `revoked_at` ставиться в тій самій транзакції, що видає token), живий
`CODE_LIFETIME` від `created_at`, тієї самої програми й адреси, `code_verifier` дає `challenge` коду за S256.
`grant_type=refresh_token` — потрібні `refresh_token` і `client_id`: живий refresh тієї самої програми; його
відкликано, видано нову пару. `resource`, якщо є, — точно `resource` коду чи refresh (інакше `invalid_target`);
немає — годиться (authorize теж його не вимагає, а token однаково прив'язано до BASE_URL + `/mcp`).
Видає access і refresh token (`ids.secret()`; у `token` лише sha256), `Bearer`, `expires_in` — `TOKEN_DAYS` у
секундах; події `token.issued` і `token.refreshed` (refs a-, k-). Відмова — 400 `{"error": КОД}` без опису,
нічого не змінено. Відповідь `/token` (і відмова) — з `Cache-Control: no-store` (`web/routes.py`).

`bearer`: заголовок `Authorization: Bearer …` → `Access` (вітрина й програма) для живого access token з
`resource` BASE_URL + `/mcp`; той самий запит оновлює `last_seen` і `calls`. Строк — `TOKEN_DAYS` від `last_seen`.
"""

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl

import psycopg

from vitryny.auth import cimd
from vitryny.base import ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Id, Link, Num, Secret
from vitryny.settings.start import TOKEN_DAYS
from vitryny.store import db

FORM_MAX = 8192  # байтів: поля /token короткі
FIELDS_MAX = 16
CODE_LIFETIME = timedelta(minutes=10)  # RFC 6749, розділ 4.1.2: код живе недовго, радять до 10 хвилин
CODE_KIND = "code"
ACCESS_KIND = "access"
REFRESH_KIND = "refresh"
_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")  # RFC 7636, розділ 4.1
_SECONDS_HI = 2**31 - 1


@dataclass(frozen=True)
class Answer:
    status: int
    record: Value


@dataclass(frozen=True)
class Access:
    """Живий access token: чия вітрина й котра програма. Номер вітрини tool бере лише звідси."""

    showcase: Id
    client: Id


class _Refused(Exception):
    """Відмова `/token`: ключ коду OAuth; виняток усередині транзакції її відкочує."""

    def __init__(self, key: str) -> None:
        self.key = key


def exchange(body: bytes) -> Answer:
    """Розбирає форму й видає пару token; 200 чи 400 з кодом RFC."""
    try:
        fields = _form(body)
        grant = fields.get("grant_type")
        if grant is None:
            raise _Refused("oauth.error.invalid_request")
        if grant == Fixed("oauth.grant_type.authorization_code").text:
            return _from_code(fields)
        if grant == Fixed("oauth.grant_type.refresh_token").text:
            return _from_refresh(fields)
        raise _Refused("oauth.error.unsupported_grant_type")
    except _Refused as refused:
        return Answer(400, {"error": Fixed(refused.key)})


def bearer(header: str) -> Access | None:
    """`Access` для заголовка `Authorization`, якщо це Bearer живого access token; інакше None. Оновлює `last_seen`."""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != Fixed("oauth.scheme.bearer").text.lower():
        return None
    try:
        secret = Secret(value.strip(" "))
    except ValueError:
        return None
    now = datetime.now(UTC)
    with db.connect() as conn:
        row = conn.execute(
            "UPDATE token SET last_seen = %s, calls = calls + 1 WHERE hash = %s AND kind = %s AND revoked_at IS NULL"
            " AND last_seen > %s AND resource = %s RETURNING showcase, client",
            (now, ids.digest(secret.value), ACCESS_KIND, now - timedelta(days=TOKEN_DAYS), Link("/mcp").url),
        ).fetchone()
    if row is None:
        return None
    try:
        return Access(Id("a", str(row[0])), Id("k", str(row[1])))
    except ValueError:
        return None


def _from_code(fields: dict[str, str]) -> Answer:
    code, redirect, client_id, verifier = (
        fields.get(name) for name in ("code", "redirect_uri", "client_id", "code_verifier")
    )
    if code is None or redirect is None or client_id is None or verifier is None:
        raise _Refused("oauth.error.invalid_request")
    if _VERIFIER.fullmatch(verifier) is None:
        raise _Refused("oauth.error.invalid_request")
    digest = _digest(code)
    program_id = _program(client_id)
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "UPDATE token SET revoked_at = %s WHERE hash = %s AND kind = %s AND revoked_at IS NULL"
            " RETURNING showcase, client, resource, challenge, redirect_uri, created_at",
            (now, digest, CODE_KIND),
        ).fetchone()
        if row is None:
            raise _Refused("oauth.error.invalid_grant")
        showcase, client, resource, challenge, redirect_uri, created_at = row
        if (
            not isinstance(created_at, datetime)
            or created_at <= now - CODE_LIFETIME
            or client != program_id
            or redirect_uri != redirect
            or not isinstance(challenge, str)
            or not hmac.compare_digest(_s256(verifier), challenge)
        ):
            raise _Refused("oauth.error.invalid_grant")
        _check_resource(fields, resource)
        number, program = _ids(showcase, client)
        answer = _issue(tx, number, program, resource, now)
        append(tx, EventType.TOKEN_ISSUED, showcase=number, refs=(number, program))
    return answer


def _from_refresh(fields: dict[str, str]) -> Answer:
    refresh, client_id = fields.get("refresh_token"), fields.get("client_id")
    if refresh is None or client_id is None:
        raise _Refused("oauth.error.invalid_request")
    digest = _digest(refresh)
    program_id = _program(client_id)
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "UPDATE token SET revoked_at = %s WHERE hash = %s AND kind = %s AND revoked_at IS NULL"
            " RETURNING showcase, client, resource, last_seen",
            (now, digest, REFRESH_KIND),
        ).fetchone()
        if row is None:
            raise _Refused("oauth.error.invalid_grant")
        showcase, client, resource, last_seen = row
        if not isinstance(last_seen, datetime) or last_seen <= now - timedelta(days=TOKEN_DAYS) or client != program_id:
            raise _Refused("oauth.error.invalid_grant")
        _check_resource(fields, resource)
        number, program = _ids(showcase, client)
        answer = _issue(tx, number, program, resource, now)
        append(tx, EventType.TOKEN_REFRESHED, showcase=number, refs=(number, program))
    return answer


def _issue(tx: psycopg.Connection[tuple[object, ...]], showcase: Id, client: Id, resource: object, now: datetime) -> Answer:
    """Нова пара access і refresh: у `token` — лише sha256; у відповідь — `Secret`."""
    access, refresh = ids.secret(), ids.secret()
    for secret, kind in ((access, ACCESS_KIND), (refresh, REFRESH_KIND)):
        tx.execute(
            "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
            " last_seen, calls, revoked_at) VALUES (%s, %s, %s, %s, %s, NULL, NULL, %s, %s, 0, NULL)",
            (ids.digest(secret), kind, showcase.value, client.value, resource, now, now),
        )
    return Answer(
        200,
        {
            "access_token": Secret(access),
            "token_type": Fixed("oauth.token_type.bearer"),
            "expires_in": Num(TOKEN_DAYS * 86400, 1, _SECONDS_HI),
            "refresh_token": Secret(refresh),
        },
    )


def _check_resource(fields: dict[str, str], resource: object) -> None:
    """`resource` запиту, якщо є, — точно той, що в коді чи refresh; інакше `invalid_target`."""
    asked = fields.get("resource")
    if asked is not None and asked != resource:
        raise _Refused("oauth.error.invalid_target")


def _ids(showcase: object, client: object) -> tuple[Id, Id]:
    try:
        return Id("a", str(showcase)), Id("k", str(client))
    except ValueError:
        raise _Refused("oauth.error.invalid_grant") from None


def _program(client_id: str) -> str:
    """k-… програми для `client_id` форми; немає такої активної — `invalid_grant` (код чи refresh не її)."""
    number = cimd.program(client_id)
    if number is None:
        raise _Refused("oauth.error.invalid_grant")
    return number


def _digest(value: str) -> str:
    """sha256 рядка, який прийшов як код чи refresh; не 32 байти base64url — `invalid_grant` (такого не видавали)."""
    try:
        return ids.digest(Secret(value).value)
    except ValueError:
        raise _Refused("oauth.error.invalid_grant") from None


def _s256(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def _form(body: bytes) -> dict[str, str]:
    """Поля форми; не ASCII, не форма, завелика чи поле двічі — `invalid_request`."""
    if len(body) > FORM_MAX:
        raise _Refused("oauth.error.invalid_request")
    try:
        pairs = parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=FIELDS_MAX)
    except (UnicodeDecodeError, ValueError):
        raise _Refused("oauth.error.invalid_request") from None
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise _Refused("oauth.error.invalid_request")
    return fields
