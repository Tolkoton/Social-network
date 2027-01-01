"""Підключені акаунти (картка 74; Docs/architecture.md, «Підключені акаунти»): людина (вітрина a-…) підключає
GitHub, LinkedIn, Facebook чи Instagram і так показує, що вона не бот; через GitHub, LinkedIn і Facebook можна й
увійти (картка 80), а через Google (картка 84) — лише увійти: довіри Google не дає (власник 2027-01-01: «Залишаю поки
що так, як є.»), тож його немає в `TRUST_PROVIDERS`, а `rep/trust.py` рахує лише їх. Кличе лише
`pages/accounts.py` (сторінка `/accounts` під сесією сторінок, вхід і повернення від сервісу), `pages/login.py` (кнопки входу), `mcp/me.py` (`linked`), `auth/delete.py` (`unlink_all`), а `enabled` —
`mcp/topics.py` і `jobs/site/workshop.py` (сервіси в питанні довіри, картка 83; лише `TRUST_PROVIDERS`).

OAuth 2.0 authorization code (RFC 6749, розділ 4.1), код обмінює сервер. Адреса повернення одна на сервіс —
`/accounts/СЕРВІС/callback` — і для підключення, і для входу. Разовий `state` — рядок `token` (sha256 рядка
`ids.secret()`, `resource` — сервіс, `challenge` — sha256 cookie браузера, тож `state` годиться лише тому самому
браузеру; діє `STATE_LIFETIME`); kind каже, що це. Подій немає: перехід до сервісу в журнал не йде. Сервіс без ID
програми в config (`available`) — None.

Підключення: `start(вітрина, сесія, сервіс)` — kind `link`, вітрина, `challenge` — sha256 рядка сесії сторінок;
сервіс уже підключено — None.

Вхід (картка 80; лише `SIGNIN_PROVIDERS`, Instagram — ні: Meta пускає лише професійні акаунти):
`signin_start(сервіс, cookie, flow, next)` — kind `signin`, вітрини немає; чекає або запит `/authorize` (`flow` —
печатка з форми сторінки входу; програма ще активна — `auth/passkey.py: flow_of`; у рядку — `client` і `pending` — свіжа
печатка `auth/flow.py: seal`), або сторінка `next` (шлях у `pending`). Печатка не годиться — None.

`back(вітрина сесії | None, cookie, сервіс, code, state, error)` — повернення від сервісу. `state` витрачається
першим (`revoked_at`); не той сервіс чи cookie, минув строк, уже витрачений — відмова. Далі `error` від сервісу
(людина скасувала чи відмовила) чи без `code` — відмова. Тоді поза транзакцією — обмін коду на token і запит номера
(`_number`): номер — лише постійний номер акаунта в сервісі; ім'я, пошта, фото, посилання на профіль і сам token не
зберігаються, token відкидається одразу після запиту номера. Збій мережі, відповідь не 200 чи без номера — відмова.
`key` — HMAC-SHA256 hex від `сервіс:номер` секретом `LINK_KEY`.
Google (OpenID Connect, https://developers.google.com/identity/openid-connect/openid-connect, звірено 2027-01-01):
scope лише `openid`; `nonce` — sha256 рядка `nonce:` + `state` (таблиця параметрів Google каже «Required»; зберігати
його не треба — `state` повертається разом з кодом). Номер — `sub` з ID token відповіді token endpoint: документ
дозволяє не перевіряти підпис, коли token прийшов прямо від Google через HTTPS в обмін на секрет програми («you can
be confident that the token you receive really comes from Google and is valid»); сервер звіряє `iss`
(`https://accounts.google.com` чи `accounts.google.com`), `aud` (ID програми) і `nonce`. Решту полів і access token
відкинуто.
- `link`: вітрина сесії мусить бути тією, що в рядку (немає сесії — `SIGNED_OUT`, як і для невідомого `state`;
  інша — `REFUSED`). Транзакція: рядок `account_link` (вітрина, сервіс, key, час) і подія `account.linked`
  (showcase, codes — сервіс, key) → `LINKED`; той самий акаунт уже в цієї вітрини — `LINKED` без події; в іншої —
  `TAKEN`; у вітрини вже є інший акаунт цього сервісу — `REFUSED`.
- `signin`: одна транзакція. `key` уже в `account_link` — це його вітрина (active; інакше відмова); немає — нова
  вітрина a-… (active, `user_handle` — новий `ids.secret()`, щоб потім додати passkey), подія `showcase.created`,
  рядок `account_link` і `account.linked`. Далі рівно те саме, що після passkey: для agent — одноразовий код
  (`auth/passkey.py: write_code`) → `passkey.Created`; для сторінок — сесія (`auth/session.py: issue`) →
  `passkey.Session`. Відмова — `FAILED` (agent) чи `passkey.Unsigned` з `next` (сторінки); нічого не записано.

`unlink(вітрина, сервіс)` — рядок стерто й подія `account.unlinked` → `UNLINKED`; рядка немає — `ABSENT`; це
останній спосіб входу (сервіс із `SIGNIN_PROVIDERS`, Google теж, інших таких акаунтів і passkey у вітрини немає) —
`LAST`, нічого не стерто. `unlink_all(tx, вітрина)` — те саме для всіх її рядків у транзакції видалення вітрини (картка 56).

Адреси сервісів — з їхньої документації (посилання біля кожного, звірено 2026-12-29).
"""

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlencode

import httpx
import psycopg

from vitryny.auth import passkey, session
from vitryny.auth.authorize import Flow
from vitryny.auth.cimd import FETCH_SECONDS
from vitryny.auth.flow import seal
from vitryny.auth.token import CODE_LIFETIME
from vitryny.base import config, ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Code, Id, Link, Secret
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

GOOGLE, GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM = "google", "github", "linkedin", "facebook", "instagram"
PROVIDERS = (GOOGLE, GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM)  # порядок рядків сторінки `/accounts` і `accounts` у `me`
TRUST_PROVIDERS = (GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM)  # ті, що дають довіру (`rep/trust.py`; Google — ні, картка 84)
SIGNIN_PROVIDERS = (GOOGLE, GITHUB, LINKEDIN, FACEBOOK)  # порядок кнопок входу (картка 80; Google перший — картка 84)
LINK_KIND = "link"  # kind token разового `state` підключення
SIGNIN_KIND = "signin"  # kind token разового `state` входу (картка 80)
STATE_LIFETIME = CODE_LIFETIME  # як код входу (RFC 6749, розділ 4.1.2: до 10 хвилин)
LINKED, TAKEN, REFUSED = "linked", "taken", "refused"
SIGNED_OUT = "signed_out"  # підключення без живої сесії (чи `state` невідомий): сторінка входу
FAILED = "failed"  # вхід agent через сервіс не вдався: сторінка «Sign-in failed»
UNLINKED, ABSENT, LAST = "unlinked", "absent", "last"  # підсумки `unlink`
# Підсумок `back`: рядок (`LINKED`, `TAKEN`, `REFUSED`, `SIGNED_OUT`, `FAILED`) чи вхід через сервіс.
Back = str | passkey.Created | passkey.Session | passkey.Unsigned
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
    # Google OpenID Connect, authorization code: https://developers.google.com/identity/openid-connect/openid-connect
    GOOGLE: _Service("google_client_id", "GOOGLE_CLIENT_SECRET", "https://accounts.google.com/o/oauth2/v2/auth", "openid"),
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
_GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
_GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})  # `iss` ID token Google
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


def enabled() -> tuple[str, ...]:
    """Ввімкнені сервіси довіри (`available`) у порядку `TRUST_PROVIDERS`: їх називає питання довіри в `topics`
    (картка 83); Google — ні (картка 84)."""
    return tuple(provider for provider in TRUST_PROVIDERS if available(provider))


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
    return _authorize_url(provider, identifier, state)


def signin_start(provider: str, binding: str, flow: str | None, next_path: str | None) -> str | None:
    """Адреса authorize сервісу з новим `state` входу (картка 80): чекає запит `/authorize` (`flow` — печатка з
    форми сторінки входу) чи сторінка `next_path`. `binding` — рядок cookie браузера. Сервіс не для входу, не
    ввімкнено чи печатка не годиться — None."""
    identifier = client_id(provider) if provider in SIGNIN_PROVIDERS else ""
    if not identifier or not binding:
        return None
    client: str | None = None
    if flow is not None:
        opened = passkey.flow_of(flow)
        if opened is None:
            return None
        client, pending = opened.client_id, seal(opened)
    elif next_path is not None:
        pending = next_path
    else:
        return None
    state = ids.secret()
    with db.connect() as conn, db.transaction(conn) as tx:
        tx.execute(
            "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
            " last_seen, calls, revoked_at, pending) VALUES (%s, %s, NULL, %s, %s, %s, NULL, %s, NULL, 0, NULL, %s)",
            (ids.digest(state), SIGNIN_KIND, client, provider, ids.digest(binding), datetime.now(UTC), pending),
        )
    return _authorize_url(provider, identifier, state)


def back(
    owner: Id | None, binding: str, provider: str, code: str | None, state: str | None, error: bool
) -> Back:
    """Повернення від сервісу (див. опис модуля): підключення — `LINKED`, `TAKEN`, `REFUSED` чи `SIGNED_OUT`; вхід —
    `passkey.Created` (agent), `passkey.Session` (сторінки), `FAILED` чи `passkey.Unsigned`."""
    spent = _spend(state, provider, binding) if state is not None else None
    if spent is None or state is None:
        return REFUSED if owner is not None else SIGNED_OUT
    if spent.kind == LINK_KIND:
        if owner is None:
            return SIGNED_OUT
        if spent.showcase != owner.value or error or not code:
            return REFUSED
        key = _key(provider, code, state)
        return REFUSED if key is None else _link(owner, provider, key)
    flow = _pending_flow(spent)
    next_path = "" if spent.client is not None else spent.pending
    refused: Back = FAILED if spent.client is not None else passkey.Unsigned(next_path, False)
    if (spent.client is not None and flow is None) or error or not code:
        return refused
    key = _key(provider, code, state)
    if key is None:
        return refused
    entered = _enter(provider, key, flow, next_path)
    return refused if entered is None else entered


def _authorize_url(provider: str, identifier: str, state: str) -> str:
    service = _SERVICES[provider]
    params = {"client_id": identifier, "redirect_uri": _redirect(provider), "state": state}
    if provider != GITHUB:
        params["response_type"] = "code"
    if service.scope is not None:
        params["scope"] = service.scope
    if provider == GOOGLE:
        params["nonce"] = _nonce(state)
    return service.authorize + "?" + urlencode(params)


def _nonce(state: str) -> str:
    """`nonce` запиту Google: sha256 hex рядка `nonce:` + `state` (ID token мусить повернути його ж)."""
    return ids.digest("nonce:" + state)


def _key(provider: str, code: str, state: str) -> str | None:
    """`key` акаунта за кодом сервісу: HMAC-SHA256 hex від `сервіс:номер` секретом `LINK_KEY`; не вдалося — None."""
    try:
        number = _number(provider, code, _nonce(state))
        return hmac.new(
            config.secret("LINK_KEY").encode("utf-8"), f"{provider}:{number}".encode(), hashlib.sha256
        ).hexdigest()
    except (_Failed, config.ConfigRefused):
        return None


def _pending_flow(spent: "_Spent") -> Flow | None:
    """Запит `/authorize`, що чекає на вхід: печатка з `pending` (видана разом зі `state`, тож не старша за нього),
    та сама програма, що в рядку, і вона ще активна; інакше None."""
    if spent.client is None:
        return None
    flow = passkey.flow_of(spent.pending)
    return flow if flow is not None and flow.client_id == spent.client else None


def _enter(
    provider: str, key: str, flow: Flow | None, next_path: str
) -> passkey.Created | passkey.Session | None:
    """Вхід через сервіс в одній транзакції: вітрина акаунта `key` чи нова (з `account_link` і подіями), тоді код для
    agent чи сесія сторінок. Вітрина не active чи той самий акаунт паралельно — None, нічого не записано."""
    code = ids.secret()
    secret = ""
    inactive = False
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            # Час — уже в транзакції: created_at вітрини й `at` її подій розходяться менш ніж на секунду (replay).
            now = datetime.now(UTC)
            row = tx.execute(
                "SELECT s.id, s.state FROM account_link a JOIN showcase s ON s.id = a.showcase"
                " WHERE a.provider = %s AND a.key = %s FOR SHARE OF s",
                (provider, key),
            ).fetchone()
            if row is not None:
                if row[1] != _ACTIVE:
                    inactive = True
                    raise psycopg.Rollback()
                owner = Id("a", str(row[0]))
            else:
                owner = Id("a", ids.new("a"))
                tx.execute(
                    "INSERT INTO showcase (id, created_at, state, user_handle) VALUES (%s, %s, %s, %s)",
                    (owner.value, now, _ACTIVE, ids.secret()),
                )
                append(tx, EventType.SHOWCASE_CREATED, showcase=owner)
                tx.execute(
                    "INSERT INTO account_link (showcase, provider, key, at) VALUES (%s, %s, %s, %s)",
                    (owner.value, provider, key, now),
                )
                append(tx, EventType.ACCOUNT_LINKED, showcase=owner, codes=(Code(provider), Code(key)))
            if flow is not None:
                passkey.write_code(tx, code, owner, flow, now)
            else:
                secret = session.issue(tx, owner, now)
    except psycopg.errors.UniqueViolation:
        return None  # той самий акаунт щойно створив вітрину іншим входом
    if inactive:
        return None
    if flow is not None:
        return passkey.Created(flow.redirect_uri, Secret(code), flow.state, owner)
    return passkey.Session(secret, next_path, owner)


def _link(owner: Id, provider: str, key: str) -> str:
    """Рядок `account_link` і `account.linked` для вітрини сесії: `LINKED`, `TAKEN` чи `REFUSED`."""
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


def unlink(owner: Id, provider: str) -> str:
    """Відключити сервіс вітрини: рядок стерто, подія `account.unlinked` — `UNLINKED`; рядка немає — `ABSENT`;
    останній спосіб входу (картка 80) — `LAST`, нічого не стерто."""
    with db.connect() as conn, db.transaction(conn) as tx:
        # FOR UPDATE: два «Disconnect» разом не зітруть обидва останні способи входу.
        tx.execute("SELECT 1 FROM showcase WHERE id = %s FOR UPDATE", (owner.value,))
        if provider in SIGNIN_PROVIDERS:
            ways = tx.execute(
                "SELECT (SELECT count(*) FROM passkey WHERE showcase = %s),"
                " (SELECT count(*) FROM account_link WHERE showcase = %s AND provider = ANY(%s) AND provider <> %s)",
                (owner.value, owner.value, list(SIGNIN_PROVIDERS), provider),
            ).fetchone()
            linked_here = tx.execute(
                "SELECT 1 FROM account_link WHERE showcase = %s AND provider = %s", (owner.value, provider)
            ).fetchone()
            if linked_here is not None and ways is not None and ways[0] == 0 and ways[1] == 0:
                return LAST
        row = tx.execute(
            "DELETE FROM account_link WHERE showcase = %s AND provider = %s RETURNING key", (owner.value, provider)
        ).fetchone()
        if row is None:
            return ABSENT
        append(tx, EventType.ACCOUNT_UNLINKED, showcase=owner, codes=(Code(provider), Code(str(row[0]))))
    return UNLINKED


def unlink_all(tx: Connection, owner: Id) -> int:
    """Усі акаунти вітрини в транзакції `tx` (видалення вітрини): рядки стерто, на кожен — `account.unlinked`."""
    rows = tx.execute("DELETE FROM account_link WHERE showcase = %s RETURNING provider, key", (owner.value,)).fetchall()
    for provider, key in sorted((str(row[0]), str(row[1])) for row in rows):
        append(tx, EventType.ACCOUNT_UNLINKED, showcase=owner, codes=(Code(provider), Code(key)))
    return len(rows)


def _redirect(provider: str) -> str:
    return Link(callback_path(provider)).url


@dataclass(frozen=True)
class _Spent:
    """Витрачений рядок `state`: kind, вітрина (для `link`), програма й `pending` (для `signin`)."""

    kind: str
    showcase: str | None
    client: str | None
    pending: str


def _spend(state: str, provider: str, binding: str) -> _Spent | None:
    """Витратити `state` kind `link` чи `signin`: виданий цьому сервісу й цьому cookie браузера (для `link` — рядку
    сесії), не старший за `STATE_LIFETIME`; інакше None."""
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "UPDATE token SET revoked_at = %s WHERE hash = %s AND kind = ANY(%s) AND revoked_at IS NULL"
            " RETURNING kind, showcase, client, resource, challenge, created_at, pending",
            (now, ids.digest(state), [LINK_KIND, SIGNIN_KIND]),
        ).fetchone()
    if row is None:
        return None
    kind, showcase, client, resource, challenge, created_at, pending = row
    fits = (
        resource == provider
        and isinstance(challenge, str)
        and hmac.compare_digest(challenge, ids.digest(binding))
        and isinstance(created_at, datetime)
        and created_at > now - STATE_LIFETIME
    )
    if not fits:
        return None
    if kind == SIGNIN_KIND and not isinstance(pending, str):
        return None
    return _Spent(
        str(kind),
        showcase if isinstance(showcase, str) else None,
        client if isinstance(client, str) else None,
        pending if isinstance(pending, str) else "",
    )


def _number(provider: str, code: str, nonce: str) -> str:
    """Постійний номер акаунта в сервісі за кодом; token живе лише тут. `nonce` — лише для Google. Не вдалося —
    `_Failed`."""
    identifier = client_id(provider)
    secret = config.secret(_SERVICES[provider].secret)
    redirect = _redirect(provider)
    try:
        with httpx.Client(follow_redirects=False, trust_env=False, timeout=FETCH_SECONDS) as http:
            if provider == GOOGLE:
                answer = _json(
                    http.post(
                        _GOOGLE_TOKEN,
                        data={
                            "code": code,
                            "client_id": identifier,
                            "client_secret": secret,
                            "redirect_uri": redirect,
                            "grant_type": "authorization_code",
                        },
                    )
                )
                return _google_sub(_field(answer, "id_token"), identifier, nonce)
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


def _google_sub(id_token: str, identifier: str, nonce: str) -> str:
    """`sub` з ID token Google (JWT: три частини base64url через крапку; див. опис модуля — підпис не перевіряється).
    `iss` не Google, `aud` не ця програма, `nonce` не той чи token не того виду — `_Failed`."""
    parts = id_token.split(".")
    if len(parts) != 3:
        raise _Failed()
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (binascii.Error, ValueError):
        raise _Failed() from None
    if not isinstance(claims, dict):
        raise _Failed()
    if claims.get("iss") not in _GOOGLE_ISSUERS or claims.get("aud") != identifier:
        raise _Failed()
    if not isinstance(claims.get("nonce"), str) or not hmac.compare_digest(claims["nonce"], nonce):
        raise _Failed()
    return _field(claims, "sub")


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
