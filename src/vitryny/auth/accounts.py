"""Підключені акаунти (картка 74; Docs/architecture.md, «Підключені акаунти»): людина (вітрина a-…) підключає
GitHub, LinkedIn, Facebook чи Instagram і так показує, що вона не бот. Кличе лише `pages/accounts.py` (сторінка
`/accounts` під сесією сторінок), `mcp/me.py` (`linked`) і `auth/delete.py` (`unlink_all`).

OAuth 2.0 authorization code (RFC 6749, розділ 4.1), код обмінює сервер. `start(вітрина, сесія, сервіс)` — адреса
authorize сервісу з разовим `state`: рядок `token` kind `link` (sha256 рядка `ids.secret()`, вітрина, `resource` —
сервіс, `challenge` — sha256 рядка сесії сторінок, тож `state` годиться лише тій самій сесії, як коди входу; діє
`STATE_LIFETIME`). Подій немає: перехід до сервісу в журнал не йде. Сервіс без ID програми в config (`available`) чи
вже підключений — None.

`finish(вітрина, сесія, сервіс, code, state, error)`: `state` витрачається першим (`revoked_at`) — не та вітрина, сесія
чи сервіс, минув строк, уже витрачений — `REFUSED`; `error` від сервісу (людина скасувала чи відмовила) чи без
`code` — `REFUSED`. Тоді поза транзакцією — обмін коду на token і запит номера (`_number`): номер — лише постійний
номер акаунта в сервісі; ім'я, пошта, фото, посилання на профіль і сам token не зберігаються, token відкидається
одразу після запиту номера. Збій мережі, відповідь не 200 чи без номера — `REFUSED`. `key` — HMAC-SHA256 hex від
`сервіс:номер` секретом `LINK_KEY`. Транзакція: рядок `account_link` (вітрина, сервіс, key, час) і подія
`account.linked` (showcase, codes — сервіс, key) → `LINKED`; той самий акаунт уже в цієї вітрини — `LINKED` без
події; в іншої — `TAKEN`; у вітрини вже є інший акаунт цього сервісу — `REFUSED`.

`unlink(вітрина, сервіс)` — рядок стерто й подія `account.unlinked`; рядка немає — False. `unlink_all(tx, вітрина)` —
те саме для всіх її рядків у транзакції видалення вітрини (картка 56).

Адреси сервісів — з їхньої документації (посилання біля кожного, звірено 2026-12-29).
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlencode

import httpx
import psycopg

from vitryny.auth.cimd import FETCH_SECONDS
from vitryny.auth.token import CODE_LIFETIME
from vitryny.base import config, ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Code, Id, Link
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM = "github", "linkedin", "facebook", "instagram"
PROVIDERS = (GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM)  # порядок рядків сторінки `/accounts` і `accounts` у `me`
LINK_KIND = "link"  # kind token разового `state`
STATE_LIFETIME = CODE_LIFETIME  # як код входу (RFC 6749, розділ 4.1.2: до 10 хвилин)
LINKED, TAKEN, REFUSED = "linked", "taken", "refused"
_ACTIVE = "active"
# Graph API Meta: поточна версія — v27.0 (https://developers.facebook.com/docs/graph-api/changelog, 2026-11-04).
GRAPH_VERSION = "v27.0"


@dataclass(frozen=True)
class _Service:
    client_id: str  # назва поля Settings з ID програми
    secret: str  # назва секрету (`config.secret`)
    authorize: str
    scope: str | None  # None — без scope (GitHub: лише публічні дані)


_SERVICES = {
    # GitHub OAuth App, web application flow:
    # https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps
    GITHUB: _Service("github_client_id", "GITHUB_CLIENT_SECRET", "https://github.com/login/oauth/authorize", None),
    # Sign In with LinkedIn using OpenID Connect:
    # https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2,
    # https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow
    LINKEDIN: _Service(
        "linkedin_client_id",
        "LINKEDIN_CLIENT_SECRET",
        "https://www.linkedin.com/oauth/v2/authorization",
        "openid profile",
    ),
    # Facebook Login, manual flow: https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow
    FACEBOOK: _Service(
        "meta_app_id", "META_APP_SECRET", f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth", "public_profile"
    ),
    # Instagram API with Instagram Login (лише професійні акаунти):
    # https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/business-login
    INSTAGRAM: _Service(
        "instagram_app_id",
        "INSTAGRAM_APP_SECRET",
        "https://www.instagram.com/oauth/authorize",
        "instagram_business_basic",
    ),
}
_GITHUB_TOKEN = "https://github.com/login/oauth/access_token"
_GITHUB_USER = "https://api.github.com/user"
_LINKEDIN_TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
_LINKEDIN_USERINFO = "https://api.linkedin.com/v2/userinfo"
_FACEBOOK_TOKEN = f"https://graph.facebook.com/{GRAPH_VERSION}/oauth/access_token"
_FACEBOOK_ME = f"https://graph.facebook.com/{GRAPH_VERSION}/me"
_INSTAGRAM_TOKEN = "https://api.instagram.com/oauth/access_token"


class _Failed(Exception):
    """Обмін коду чи запит номера не вдався: мережа, відповідь не 200 чи без потрібного поля."""


def client_id(provider: str) -> str:
    """ID програми сервісу з config; порожньо — підключення не ввімкнено."""
    return str(getattr(config.load(), _SERVICES[provider].client_id))


def available(provider: str) -> bool:
    return bool(client_id(provider))


def callback_path(provider: str) -> str:
    """Адреса повернення від сервісу (шлях від BASE_URL)."""
    return f"/accounts/{provider}/callback"


def linked(conn: Connection, owner: Id) -> list[str]:
    """Сервіси, підключені до вітрини, у порядку `PROVIDERS`."""
    rows = conn.execute("SELECT provider FROM account_link WHERE showcase = %s", (owner.value,)).fetchall()
    found = {str(row[0]) for row in rows}
    return [provider for provider in PROVIDERS if provider in found]


def start(owner: Id, session: str, provider: str) -> str | None:
    """Адреса authorize сервісу з новим `state`; сервіс не ввімкнено чи вже підключено — None."""
    identifier = client_id(provider)
    if not identifier:
        return None
    service = _SERVICES[provider]
    state = ids.secret()
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        if provider in linked(tx, owner):
            return None
        tx.execute(
            "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
            " last_seen, calls, revoked_at) VALUES (%s, %s, %s, NULL, %s, %s, NULL, %s, NULL, 0, NULL)",
            (ids.digest(state), LINK_KIND, owner.value, provider, ids.digest(session), now),
        )
    params = {"client_id": identifier, "redirect_uri": _redirect(provider), "state": state}
    if provider != GITHUB:
        params["response_type"] = "code"
    if service.scope is not None:
        params["scope"] = service.scope
    return service.authorize + "?" + urlencode(params)


def finish(owner: Id, session: str, provider: str, code: str | None, state: str | None, error: bool) -> str:
    """Повернення від сервісу: `LINKED`, `TAKEN` чи `REFUSED` (див. опис модуля)."""
    if state is None or not _spend(owner, session, provider, state) or error or not code:
        return REFUSED
    try:
        number = _number(provider, code)
        key = hmac.new(
            config.secret("LINK_KEY").encode("utf-8"), f"{provider}:{number}".encode(), hashlib.sha256
        ).hexdigest()
    except (_Failed, config.ConfigRefused):
        return REFUSED
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        # Вітрина ще active: FOR SHARE чекає транзакцію видалення (`auth/delete.py` бере FOR UPDATE).
        alive = tx.execute("SELECT state FROM showcase WHERE id = %s FOR SHARE", (owner.value,)).fetchone()
        if alive is None or alive[0] != _ACTIVE:
            return REFUSED
        row = tx.execute(
            "INSERT INTO account_link (showcase, provider, key, at) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING showcase",
            (owner.value, provider, key, now),
        ).fetchone()
        if row is not None:
            append(tx, EventType.ACCOUNT_LINKED, showcase=owner, codes=(Code(provider), Code(key)))
            return LINKED
        holder = tx.execute(
            "SELECT showcase FROM account_link WHERE provider = %s AND key = %s", (provider, key)
        ).fetchone()
    if holder is None:
        return REFUSED  # у вітрини вже є інший акаунт цього сервісу
    return LINKED if holder[0] == owner.value else TAKEN


def unlink(owner: Id, provider: str) -> bool:
    """Відключити сервіс вітрини: рядок стерто, подія `account.unlinked`; рядка немає — False."""
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "DELETE FROM account_link WHERE showcase = %s AND provider = %s RETURNING key", (owner.value, provider)
        ).fetchone()
        if row is None:
            return False
        append(tx, EventType.ACCOUNT_UNLINKED, showcase=owner, codes=(Code(provider), Code(str(row[0]))))
    return True


def unlink_all(tx: Connection, owner: Id) -> int:
    """Усі акаунти вітрини в транзакції `tx` (видалення вітрини): рядки стерто, на кожен — `account.unlinked`."""
    rows = tx.execute("DELETE FROM account_link WHERE showcase = %s RETURNING provider, key", (owner.value,)).fetchall()
    for provider, key in sorted((str(row[0]), str(row[1])) for row in rows):
        append(tx, EventType.ACCOUNT_UNLINKED, showcase=owner, codes=(Code(provider), Code(key)))
    return len(rows)


def _redirect(provider: str) -> str:
    return Link(callback_path(provider)).url


def _spend(owner: Id, session: str, provider: str, state: str) -> bool:
    """Витратити `state`: той, що видано цій вітрині, цій сесії й цьому сервісу, не старший за `STATE_LIFETIME`."""
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "UPDATE token SET revoked_at = %s WHERE hash = %s AND kind = %s AND revoked_at IS NULL"
            " RETURNING showcase, resource, challenge, created_at",
            (now, ids.digest(state), LINK_KIND),
        ).fetchone()
    if row is None:
        return False
    showcase, resource, challenge, created_at = row
    return (
        showcase == owner.value
        and resource == provider
        and isinstance(challenge, str)
        and hmac.compare_digest(challenge, ids.digest(session))
        and isinstance(created_at, datetime)
        and created_at > now - STATE_LIFETIME
    )


def _number(provider: str, code: str) -> str:
    """Постійний номер акаунта в сервісі за кодом; token живе лише тут. Не вдалося — `_Failed`."""
    identifier = client_id(provider)
    secret = config.secret(_SERVICES[provider].secret)
    redirect = _redirect(provider)
    try:
        with httpx.Client(follow_redirects=False, trust_env=False, timeout=FETCH_SECONDS) as http:
            if provider == GITHUB:
                answer = _json(
                    http.post(
                        _GITHUB_TOKEN,
                        data={"client_id": identifier, "client_secret": secret, "code": code, "redirect_uri": redirect},
                        headers={"Accept": "application/json"},
                    )
                )
                user = _json(
                    http.get(
                        _GITHUB_USER,
                        headers={
                            "Authorization": "Bearer " + _field(answer, "access_token"),
                            "Accept": "application/vnd.github+json",
                        },
                    )
                )
                return _field(user, "id")
            if provider == LINKEDIN:
                answer = _json(
                    http.post(
                        _LINKEDIN_TOKEN,
                        data={
                            "grant_type": "authorization_code",
                            "code": code,
                            "client_id": identifier,
                            "client_secret": secret,
                            "redirect_uri": redirect,
                        },
                    )
                )
                user = _json(
                    http.get(_LINKEDIN_USERINFO, headers={"Authorization": "Bearer " + _field(answer, "access_token")})
                )
                return _field(user, "sub")
            if provider == FACEBOOK:
                answer = _json(
                    http.get(
                        _FACEBOOK_TOKEN,
                        params={
                            "client_id": identifier,
                            "redirect_uri": redirect,
                            "client_secret": secret,
                            "code": code,
                        },
                    )
                )
                user = _json(
                    http.get(_FACEBOOK_ME, params={"fields": "id", "access_token": _field(answer, "access_token")})
                )
                return _field(user, "id")
            answer = _json(
                http.post(
                    _INSTAGRAM_TOKEN,
                    data={
                        "client_id": identifier,
                        "client_secret": secret,
                        "grant_type": "authorization_code",
                        "redirect_uri": redirect,
                        "code": code,
                    },
                )
            )
            # Документ показує відповідь у `data: [{access_token, user_id, permissions}]`; старіша — без обгортки.
            data = answer.get("data")
            if isinstance(data, list) and data and isinstance(data[0], dict):
                answer = data[0]
            return _field(answer, "user_id")
    except (httpx.HTTPError, OSError, ValueError):
        raise _Failed() from None


def _json(response: httpx.Response) -> dict[str, object]:
    if response.status_code != 200:
        raise _Failed()
    body = response.json()
    if not isinstance(body, dict):
        raise _Failed()
    return body


def _field(body: dict[str, object], name: str) -> str:
    """Рядок поля `name` (число — його цифри); немає, порожнє чи не з видимих знаків ASCII — `_Failed`."""
    value = body.get(name)
    if isinstance(value, bool) or not isinstance(value, str | int):
        raise _Failed()
    text = str(value)
    if not text or not text.isascii() or not text.isprintable():
        raise _Failed()
    return text
