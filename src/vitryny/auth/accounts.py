"""Підключені акаунти (картка 74; Docs/architecture.md, «Підключені акаунти»): людина (вітрина a-…) підключає
GitHub, LinkedIn, Facebook чи Instagram і так показує, що вона не бот; через GitHub, LinkedIn і Facebook можна й
увійти (картка 80), а через Google (картка 84) — лише увійти: довіри Google не дає (власник 2027-01-01: «Залишаю поки
що так, як є.»), тож його немає в `TRUST_PROVIDERS`, а `rep/trust.py` рахує лише їх. Кличе лише
`pages/accounts.py` (сторінка `/accounts` під сесією сторінок, вхід і повернення від сервісу), `pages/login.py` (кнопки входу), `pages/delete.py`
(`confirmable`, `delete_start` — картка 87), `mcp/me.py` (`linked`), `auth/delete.py` (`unlink_all`), `auth/merge.py`
(`PROVIDERS`, картка 89), а `enabled` —
`mcp/topics.py` і `jobs/site/workshop.py` (сервіси в питанні довіри, картка 83; лише `TRUST_PROVIDERS`).

OAuth 2.0 authorization code (RFC 6749, розділ 4.1), код обмінює сервер. Адреса повернення одна на сервіс —
`/accounts/СЕРВІС/callback` — і для підключення, і для входу. Разовий `state` — рядок `token` (sha256 рядка
`ids.secret()`, `resource` — сервіс, `challenge` — sha256 cookie браузера, тож `state` годиться лише тому самому
браузеру; діє `STATE_LIFETIME`); kind каже, що це (`link`, `signin`, `delete`, `attach` — картка 88). Подій немає: перехід до сервісу в журнал не йде. Сервіс без ID
програми в config (`available`) — None.

Підключення: `start(вітрина, сесія, сервіс)` — kind `link`, вітрина, `challenge` — sha256 рядка сесії сторінок;
сервіс уже підключено — None.

Вхід (картка 80; лише `SIGNIN_PROVIDERS`, Instagram — ні: Meta пускає лише професійні акаунти):
`signin_start(сервіс, cookie, flow, next)` — kind `signin`, вітрини немає; чекає або запит `/authorize` (`flow` —
печатка з форми сторінки входу; програма ще активна — `auth/passkey.py: flow_of`; у рядку — `client` і `pending` — свіжа
печатка `auth/flow.py: seal`), або сторінка `next` (шлях у `pending`). Печатка не годиться — None.

`back(вітрина сесії | None, cookie, сервіс, code, state, error)` — повернення від сервісу. `state` витрачається
першим (`revoked_at`); не той сервіс чи cookie, минув строк, уже витрачений — відмова. Далі `error` від сервісу
(людина скасувала — `CANCELLED` — чи відмовила) чи без `code` — відмова. Тоді поза транзакцією — обмін коду на token і запит номера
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
  (showcase, codes — сервіс, key) → `LINKED`; той самий акаунт уже в цієї вітрини — `LINKED` без події; в іншої
  вітрини active — `Twin` (картка 89: свіжий вхід довів, що та вітрина теж цієї людини; далі сторінка злиття,
  `auth/merge.py`), в іншої не active — `TAKEN`; у вітрини вже є інший акаунт цього сервісу — `REFUSED`.
- `signin`: одна транзакція. `key` уже в `account_link` — це його вітрина (active; інакше відмова). Далі рівно те
  саме, що після passkey: для agent — одноразовий код (`auth/passkey.py: write_code`) → `passkey.Created`; для
  сторінок — сесія (`auth/session.py: issue`) → `passkey.Session`. Відмова — `Declined` (картка 85: сервіс, чи людина
  скасувала, запит `/authorize`, що ще чекає, чи `next` сторінок); нічого не записано.
- Незнайомий акаунт (картка 88; власник 2027-01-01: «Має бути фактично дві опції: зробити нову херню з Google і
  зайти з Google. Вони мають змерджитись в кінці»): `key` немає в `account_link` — нічого не записано, `Unknown` з
  печаткою `pending_seal` (`auth/flow.py: seal_payload`: сервіс, `key` — не номер, sha256 рядка cookie браузера,
  свіжа печатка запиту `/authorize` для agent чи шлях `next` сторінок; діє `STATE_LIFETIME`; номер акаунта ніде не
  зберігається). Печатку між кроками тримає лише сторінка (приховане поле); `pending_of` приймає її лише від того
  самого cookie. Далі людина вибирає:
  - `create(печатка, cookie)` — «New here?…»: як вхід до картки 88 — нова вітрина a-… (active, `user_handle` — новий
    `ids.secret()`, щоб потім додати passkey), подія `showcase.created`, рядок `account_link` і `account.linked` в
    одній транзакції з кодом чи сесією (акаунт тим часом уже має вітрину — просто вхід до неї);
  - «I already have one…» — вхід до своєї вітрини passkey-ем (`auth/passkey.py: signin` з `adding` → `Proved`) чи
    іншим сервісом (`signin_start` з `adding`: kind `attach`, печатка — у `pending` рядка; у `back` акаунт цього
    сервісу мусить уже мати active вітрину, інакше `Unattached` з `choice.unknown`, рядок `choice`/`unknown_account`),
    тоді `attach(вітрина, печатка, cookie)`: за правилами `link` (`_linked`) рядок `account_link` і `account.linked`
    і в тій самій транзакції код для agent чи сесія сторінок. У вітрини вже інший акаунт цього сервісу —
    `Unattached` з `choice.other_account`, акаунт тим часом уже в іншої — з `accounts.taken`, вітрина не active — без
    речення; нічого не змінено (транзакцію відкочено). Запиту agent уже немає — `Declined` (`choice`/`flow_gone`);
    печатка не годиться — None (сторінка входу «Time’s up…»).

Причина відмови (картка 85). Кожна невдача підключення чи входу через сервіс — один рядок JSON у stdout (`failed`,
як рядок MCP картки 08: `encode`, лише наші `Code` і `Num`): `account` — сервіс, `stage` — крок, `reason` — сталий
код, `status` — код HTTP відповіді сервісу (чи null), `error` — поле `error` сервісу з `OAUTH_ERRORS` (інше — `other`;
немає — null). Коду, `state`, token, секрету, cookie й номера акаунта рядок не має. Кроки й причини:
- `start` (`pages/accounts.py: begin`): `form` — форма не того вигляду, `seal` — печатка не годиться, `origin` —
  форма з чужого сайту;
- `return`: `state_unknown` (немає такого `state` чи він іншого сервісу), `state_spent`, `state_expired`,
  `cookie_mismatch` (інший браузер чи сесія), `provider_error` (сервіс повернув `error`), `code_missing`,
  `signed_out` (підключення без сесії), `other_showcase` (підключення з іншої сесії), `flow_gone` (запит agent уже
  не чекає), `other_showcase` теж для видалення (картка 87: `state` іншої вітрини);
- `config`: `secret_missing` (секрету сервісу чи `LINK_KEY` немає);
- `token` (обмін коду): `network`, `token_status` (не 200 чи поле `error`), `token_shape` (не JSON-об'єкт, немає
  token);
- `user` (запит номера, не Google): `network`, `user_status`, `user_shape`, `number_missing`;
- `id_token` (Google): `token_shape`, `id_token_iss`, `id_token_aud`, `id_token_nonce`, `number_missing`;
- `link`: `taken`, `other_account` (у вітрини вже інший акаунт сервісу), `showcase_inactive` (і для `attach`, картка 88);
- `choice` (картка 88): `seal` (печатка незнайомого акаунта не годиться: підпис, строк, cookie, сервіс), `flow_gone`,
  `unknown_account` (вхід іншим сервісом, щоб додати, а його акаунта теж немає в мережі);
- `enter`: `showcase_inactive`, `account_race` (той самий акаунт паралельно створив вітрину);
- `delete` (картка 87): `other_account` (номер не той, що підключено до вітрини), `passkey` (у вітрини вже є passkey).
Cloud Logging: `jsonPayload.account:*` (див. Docs/architecture.md, «Підключені акаунти»).

Підтвердження видалення (картка 87; власник 2027-01-01: «Вхід Google аккаунтом додай.»): вітрину без жодного passkey
(вхід через сервіс, картки 80 і 84) видаляє свіжий вхід через один з її сервісів входу. `confirmable(вітрина)` —
сервіси з `SIGNIN_PROVIDERS`, підключені до неї й ввімкнені (`available`), у тому самому порядку; у вітрини є passkey —
порожньо (тоді лише passkey, картка 56). `delete_start(вітрина, сесія, сервіс)` — kind `delete`, вітрина,
`challenge` — sha256 рядка сесії сторінок (як `link`), діє `STATE_LIFETIME`; сервіс не з `confirmable` чи вітрина не
active — None. У `back` kind `delete`: без сесії — `SIGNED_OUT`; вітрина сесії не та, що в рядку (`other_showcase`),
`state` не годиться, `error` чи без `code` — `Unconfirmed`; тоді номер акаунта, як для входу, і `key` мусить бути
тим самим, що в `account_link` цієї вітрини для цього сервісу (інакше `delete`/`other_account`), а passkey у вітрини
досі немає (інакше `delete`/`passkey`) → `Confirmed(вітрина)`: далі `pages/delete.py` кличе
`auth/delete.py: delete_showcase`. Будь-яка відмова — `Unconfirmed` з рядком `failed`, нічого не стерто.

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
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlencode

import httpx
import psycopg

from vitryny.auth import passkey, session
from vitryny.auth.authorize import Flow
from vitryny.auth.cimd import FETCH_SECONDS
from vitryny.auth.flow import seal, seal_payload, unseal_payload
from vitryny.auth.token import CODE_LIFETIME
from vitryny.base import config, ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value, encode
from vitryny.out.values import Code, Id, Link, Num, Secret
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

GOOGLE, GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM = "google", "github", "linkedin", "facebook", "instagram"
PROVIDERS = (GOOGLE, GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM)  # порядок рядків сторінки `/accounts` і `accounts` у `me`
TRUST_PROVIDERS = (GITHUB, LINKEDIN, FACEBOOK, INSTAGRAM)  # ті, що дають довіру (`rep/trust.py`; Google — ні, картка 84)
SIGNIN_PROVIDERS = (GOOGLE, GITHUB, LINKEDIN, FACEBOOK)  # порядок кнопок входу (картка 80; Google перший — картка 84)
LINK_KIND = "link"  # kind token разового `state` підключення
SIGNIN_KIND = "signin"  # kind token разового `state` входу (картка 80)
DELETE_KIND = "delete"  # kind token разового `state` підтвердження видалення вітрини без passkey (картка 87)
ATTACH_KIND = "attach"  # kind token разового `state` входу, щоб додати незнайомий акаунт до своєї вітрини (картка 88)
STATE_LIFETIME = CODE_LIFETIME  # як код входу (RFC 6749, розділ 4.1.2: до 10 хвилин)
LINKED, TAKEN, REFUSED = "linked", "taken", "refused"
SIGNED_OUT = "signed_out"  # підключення без живої сесії (чи `state` невідомий): сторінка входу
UNLINKED, ABSENT, LAST = "unlinked", "absent", "last"  # підсумки `unlink`
_ANOTHER = "another"  # `_linked`: у вітрини вже інший акаунт цього сервісу (для `link` — `REFUSED`)
# Коди поля `error`, які рядок журналу пише як є (картка 85): RFC 6749, 4.1.2.1 і 5.2; LinkedIn — скасування
# (https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow); Google і GitHub —
# `redirect_uri_mismatch`, GitHub — ще `bad_verification_code` та `incorrect_client_credentials`
# (https://docs.github.com/en/apps/oauth-apps/maintaining-oauth-apps/troubleshooting-oauth-app-access-token-request-errors).
OAUTH_ERRORS = frozenset(
    {
        "invalid_request",
        "unauthorized_client",
        "access_denied",
        "unsupported_response_type",
        "invalid_scope",
        "server_error",
        "temporarily_unavailable",
        "invalid_client",
        "invalid_grant",
        "unsupported_grant_type",
        "redirect_uri_mismatch",
        "bad_verification_code",
        "incorrect_client_credentials",
        "user_cancelled_login",
        "user_cancelled_authorize",
    }
)
CANCELLED = frozenset({"access_denied", "user_cancelled_login", "user_cancelled_authorize"})  # людина скасувала
_OTHER = "other"  # поле `error` не з `OAUTH_ERRORS`
_ACTIVE = "active"
# Печатка незнайомого акаунта між кроками (картка 88): сервіс, `key`, sha256 рядка cookie браузера, печатка запиту
# `/authorize` (agent; інакше None) і шлях `next` (сторінки; інакше None).
_PENDING = frozenset({"provider", "key", "binding", "flow", "next", "issued_at"})
_KEY = frozenset("0123456789abcdef")


@dataclass(frozen=True)
class Declined:
    """Вхід через сервіс не вдався (картка 85): сервіс, чи людина скасувала, для кого вхід (`for_agent`), запит
    `/authorize`, що ще чекає (agent; None — уже ні), і шлях сторінок `next` (для agent — порожньо)."""

    provider: str
    cancelled: bool
    for_agent: bool
    flow: Flow | None
    next: str


@dataclass(frozen=True)
class Twin:
    """Підключення: акаунт сервісу вже належить іншій вітрині `source` (active) — двійнику людини (картка 89). `key` —
    той акаунт; нічого не записано."""

    provider: str
    key: str
    source: Id


@dataclass(frozen=True)
class Confirmed:
    """Видалення вітрини `owner` підтверджено свіжим входом через її сервіс (картка 87)."""

    owner: Id


@dataclass(frozen=True)
class Unconfirmed:
    """Підтвердження видалення через сервіс не вдалося (картка 87): сервіс і чи людина скасувала."""

    provider: str
    cancelled: bool


@dataclass(frozen=True)
class Unknown:
    """Вхід через сервіс з акаунтом, якого немає в `account_link` (картка 88): нічого не записано; сервіс і печатка
    `pending` для сторінки вибору («New here?…» чи «I already have one…»)."""

    provider: str
    pending: str


@dataclass(frozen=True)
class Pending:
    """Печатка незнайомого акаунта годиться (картка 88): сервіс, `key`, для кого вхід (`for_agent`), запит
    `/authorize`, що ще чекає (agent; None — уже ні), і шлях сторінок `next` (для agent — порожньо)."""

    provider: str
    key: str
    for_agent: bool
    flow: Flow | None
    next: str


@dataclass(frozen=True)
class Unattached:
    """Незнайомий акаунт не додано до вітрини (картка 88), нічого не змінено: печатка `pending` (та сама — спробувати
    ще раз), його сервіс, речення для сторінки «Sign in to add…» (`said` — ключ `pages/words.py`, `{name}` — сервіс
    `named`) чи невдалий вхід через інший сервіс (`service`: сервіс і чи людина скасувала)."""

    pending: str
    provider: str
    said: str | None = None
    named: str = ""
    service: tuple[str, bool] | None = None


# Підсумок `back`: рядок (`LINKED`, `TAKEN`, `REFUSED`, `SIGNED_OUT`), двійник (картка 89), вхід через сервіс,
# незнайомий акаунт (картка 88), підтвердження видалення чи невдале додавання (картка 88).
Back = str | Twin | passkey.Created | passkey.Session | Declined | Confirmed | Unconfirmed | Unknown | Unattached
# Підсумок `attach` і `create` (картка 88); None — печатка незнайомого акаунта вже не годиться.
Attached = passkey.Created | passkey.Session | Unattached | Declined | None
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
    """Крок через сервіс не вдався: `stage` і `reason` — сталі коди (див. опис модуля), `status` — код HTTP
    відповіді сервісу, `error` — її поле `error` (як прийшло; `failed` звіряє з `OAUTH_ERRORS`)."""

    def __init__(self, stage: str, reason: str, status: int | None = None, error: object = None) -> None:
        super().__init__(stage, reason)
        self.stage, self.reason, self.status, self.error = stage, reason, status, error


def failed(provider: str, stage: str, reason: str, status: int | None = None, error: object = None) -> None:
    """Рядок журналу про невдачу через сервіс (картка 85): один рядок JSON у stdout, лише сталі коди й число.
    `provider` — з `PROVIDERS`, `stage` і `reason` — наші коди; `error` не з `OAUTH_ERRORS` — `other`."""
    shown: Value = None
    if error is not None:
        shown = Code(error if isinstance(error, str) and error in OAUTH_ERRORS else _OTHER)
    line: Value = {
        "account": Code(provider),
        "stage": Code(stage),
        "reason": Code(reason),
        "status": Num(status, 100, 599) if status is not None and 100 <= status <= 599 else None,
        "error": shown,
    }
    sys.stdout.buffer.write(encode(line) + b"\n")
    sys.stdout.flush()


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


def confirmable(owner: Id) -> list[str]:
    """Сервіси, якими можна підтвердити видалення вітрини (картка 87): з `SIGNIN_PROVIDERS`, підключені й ввімкнені,
    у їхньому порядку; у вітрини є passkey — порожньо."""
    with db.connect() as conn:
        keys = conn.execute("SELECT 1 FROM passkey WHERE showcase = %s LIMIT 1", (owner.value,)).fetchone()
        found = linked(conn, owner)
    if keys is not None:
        return []
    return [provider for provider in SIGNIN_PROVIDERS if provider in found and available(provider)]


def delete_start(owner: Id, session: str, provider: str) -> str | None:
    """Адреса authorize сервісу з новим `state` підтвердження видалення (картка 87); сервіс не з `confirmable`,
    вітрина не active чи немає рядка сесії — None."""
    identifier = client_id(provider) if provider in SIGNIN_PROVIDERS else ""
    if not identifier or not session:
        return None
    state = ids.secret()
    with db.connect() as conn, db.transaction(conn) as tx:
        alive = tx.execute("SELECT state FROM showcase WHERE id = %s FOR SHARE", (owner.value,)).fetchone()
        keys = tx.execute("SELECT 1 FROM passkey WHERE showcase = %s LIMIT 1", (owner.value,)).fetchone()
        if alive is None or alive[0] != _ACTIVE or keys is not None or provider not in linked(tx, owner):
            return None
        tx.execute(
            "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
            " last_seen, calls, revoked_at) VALUES (%s, %s, %s, NULL, %s, %s, NULL, %s, NULL, 0, NULL)",
            (ids.digest(state), DELETE_KIND, owner.value, provider, ids.digest(session), datetime.now(UTC)),
        )
    return _authorize_url(provider, identifier, state)


def signin_start(
    provider: str, binding: str, flow: str | None, next_path: str | None, adding: str | None = None
) -> str | None:
    """Адреса authorize сервісу з новим `state` входу (картка 80): чекає запит `/authorize` (`flow` — печатка з
    форми сторінки входу) чи сторінка `next_path`; `adding` — печатка незнайомого акаунта (картка 88: вхід, щоб
    додати його до своєї вітрини; kind `attach`, печатка — у `pending`; сервіс — інший, ніж у печатці). `binding` —
    рядок cookie браузера. Сервіс не для входу, не ввімкнено чи печатка не годиться — None."""
    identifier = client_id(provider) if provider in SIGNIN_PROVIDERS else ""
    if not identifier or not binding:
        return None
    client: str | None = None
    kind = SIGNIN_KIND
    if adding is not None:
        waiting = pending_of(adding, binding)
        if waiting is None or waiting.provider == provider:
            return None
        kind, pending = ATTACH_KIND, adding
    elif flow is not None:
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
            (ids.digest(state), kind, client, provider, ids.digest(binding), datetime.now(UTC), pending),
        )
    return _authorize_url(provider, identifier, state)


def back(
    owner: Id | None, binding: str, provider: str, code: str | None, state: str | None, error: str | None
) -> Back:
    """Повернення від сервісу (див. опис модуля): підключення — `LINKED`, `Twin`, `TAKEN`, `REFUSED` чи `SIGNED_OUT`; вхід —
    `passkey.Created` (agent), `passkey.Session` (сторінки) чи `Declined`; підтвердження видалення (картка 87) —
    `Confirmed`, `Unconfirmed` чи `SIGNED_OUT`. `error` — поле `error` повернення (None — його немає). Кожна невдача —
    рядок `failed`."""
    spent = _spend(state, provider, binding) if state is not None else None
    if spent is None or state is None:
        failed(provider, "return", "state_unknown")
        return REFUSED if owner is not None else SIGNED_OUT
    reason = spent.reason
    if reason is None and error is not None:
        reason = "provider_error"
    elif reason is None and not code:
        reason = "code_missing"
    if spent.kind == LINK_KIND:
        if owner is None:
            failed(provider, "return", reason or "signed_out", error=error)
            return SIGNED_OUT
        if reason is None and spent.showcase != owner.value:
            reason = "other_showcase"
        if reason is not None or not code:
            failed(provider, "return", reason or "code_missing", error=error)
            return REFUSED
        try:
            return _link(owner, provider, _key(provider, code, state))
        except _Failed as stopped:
            failed(provider, stopped.stage, stopped.reason, stopped.status, stopped.error)
            return REFUSED
    if spent.kind == DELETE_KIND:
        return _confirm(owner, provider, spent, reason, code, state, error)
    if spent.kind == ATTACH_KIND:
        return _attach_back(binding, provider, spent, reason, code, state, error)
    # Запит agent — лише з `state`, що годиться цьому браузеру: чужий чи вже витрачений свіжої печатки не дає.
    flow = _pending_flow(spent) if spent.reason is None else None
    for_agent = spent.client is not None
    next_path = "" if for_agent else spent.pending
    if reason is None and for_agent and flow is None:
        reason = "flow_gone"
    refused = Declined(provider, reason == "provider_error" and error in CANCELLED, for_agent, flow, next_path)
    if reason is not None or not code:
        failed(provider, "return", reason or "code_missing", error=error)
        return refused
    try:
        key = _key(provider, code, state)
        entered = _enter(provider, key, flow, next_path, create=False)
    except _Failed as stopped:
        failed(provider, stopped.stage, stopped.reason, stopped.status, stopped.error)
        return refused
    if entered is None:  # незнайомий акаунт (картка 88): вітрини не створено, далі — сторінка вибору
        return Unknown(provider, pending_seal(provider, key, binding, flow, next_path))
    return entered


def pending_seal(provider: str, key: str, binding: str, flow: Flow | None, next_path: str) -> str:
    """Печатка незнайомого акаунта (картка 88; `auth/flow.py: seal_payload`): сервіс, `key` (не номер), sha256 рядка
    cookie браузера `binding`, свіжа печатка запиту `/authorize` (`seal`; agent) чи шлях `next` (сторінки)."""
    payload: dict[str, object] = {
        "provider": provider,
        "key": key,
        "binding": ids.digest(binding),
        "flow": None if flow is None else seal(flow),
        "next": next_path if flow is None else None,
    }
    return seal_payload(payload).value


def pending_of(sealed: str, binding: str) -> Pending | None:
    """Печатка незнайомого акаунта годиться (картка 88): підпис і рівно свій набір полів, не старша за
    `STATE_LIFETIME`, видана цьому cookie браузера (`binding`), сервіс — з `SIGNIN_PROVIDERS`, `key` — hex sha256.
    Запит `/authorize`, якого вже немає (`passkey.flow_of`), — `flow` None при `for_agent`. Не годиться — None."""
    payload = unseal_payload(sealed, _PENDING, int(STATE_LIFETIME.total_seconds()))
    if payload is None or not binding:
        return None
    provider, key, bound, flow, next_path = (payload[name] for name in ("provider", "key", "binding", "flow", "next"))
    if not isinstance(provider, str) or provider not in SIGNIN_PROVIDERS:
        return None
    if not isinstance(key, str) or len(key) != 64 or not set(key) <= _KEY:
        return None
    if not isinstance(bound, str) or not hmac.compare_digest(bound, ids.digest(binding)):
        return None
    if isinstance(flow, str) and next_path is None:
        return Pending(provider, key, True, passkey.flow_of(flow), "")
    if flow is None and isinstance(next_path, str):
        return Pending(provider, key, False, None, next_path)
    return None


def create(sealed: str, binding: str) -> Attached:
    """«New here? Create my point of interest with …» (картка 88): нова вітрина для незнайомого акаунта з печатки —
    як вхід до картки 88 (`_enter`; акаунт тим часом уже має вітрину — вхід до неї): код для agent чи сесія сторінок.
    Печатка не годиться — None; запиту agent уже немає чи вхід не вдався — `Declined`."""
    opened = pending_of(sealed, binding)
    if opened is None:
        return None
    refused = Declined(opened.provider, False, opened.for_agent, opened.flow, opened.next)
    if opened.for_agent and opened.flow is None:
        failed(opened.provider, "choice", "flow_gone")
        return refused
    try:
        return _enter(opened.provider, opened.key, opened.flow, opened.next, create=True)
    except _Failed as stopped:
        failed(opened.provider, stopped.stage, stopped.reason)
        return refused


def attach(owner: Id, sealed: str, binding: str) -> Attached:
    """Вхід удався до вітрини `owner` (passkey чи інший сервіс; картка 88): незнайомий акаунт з печатки додається до
    неї за правилами `link` і тоді, в тій самій транзакції, код для agent чи сесія сторінок. У неї вже інший акаунт
    цього сервісу — `Unattached` з `choice.other_account`; акаунт тим часом уже в іншої вітрини — з `accounts.taken`;
    вітрина не active — `Unattached` без речення; запиту agent уже немає — `Declined`. Нічого не змінено. Печатка не
    годиться — None."""
    opened = pending_of(sealed, binding)
    if opened is None:
        return None
    provider = opened.provider
    if opened.for_agent and opened.flow is None:
        failed(provider, "choice", "flow_gone")
        return Declined(provider, False, True, None, "")
    code = ids.secret()
    secret = ""
    result = LINKED
    with db.connect() as conn, db.transaction(conn) as tx:
        now = datetime.now(UTC)
        result = _linked(tx, owner, provider, opened.key, now)
        if result != LINKED:
            raise psycopg.Rollback()
        if opened.flow is not None:
            passkey.write_code(tx, code, owner, opened.flow, now)
        else:
            secret = session.issue(tx, owner, now)
    if result == TAKEN:
        return Unattached(sealed, provider, "accounts.taken")
    if result == _ANOTHER:
        return Unattached(sealed, provider, "choice.other_account", provider)
    if result != LINKED:
        return Unattached(sealed, provider)
    if opened.flow is not None:
        return passkey.Created(opened.flow.redirect_uri, Secret(code), opened.flow.state, owner)
    return passkey.Session(secret, opened.next, owner)


def _attach_back(
    binding: str, provider: str, spent: "_Spent", reason: str | None, code: str | None, state: str, error: str | None
) -> Back:
    """Повернення kind `attach` (картка 88): вхід через інший сервіс, щоб додати незнайомий акаунт з печатки
    (`pending` рядка) до своєї вітрини. Акаунт цього входу мусить уже мати вітрину (active) — тоді `attach`; немає —
    `Unattached` з `choice.unknown`; невдалий вхід — `Unattached` з `service`; печатка вже не годиться — `Declined`
    (сторінка входу)."""
    opened = pending_of(spent.pending, binding)
    if opened is None:
        failed(provider, "choice", "seal")
        return Declined(provider, False, False, None, "")
    cancelled = reason == "provider_error" and error in CANCELLED
    again = Unattached(spent.pending, opened.provider, service=(provider, cancelled))
    if reason is not None or not code:
        failed(provider, "return", reason or "code_missing", error=error)
        return again
    try:
        key = _key(provider, code, state)
    except _Failed as stopped:
        failed(provider, stopped.stage, stopped.reason, stopped.status, stopped.error)
        return again
    with db.connect() as conn:
        row = conn.execute(
            "SELECT s.id FROM account_link a JOIN showcase s ON s.id = a.showcase"
            " WHERE a.provider = %s AND a.key = %s AND s.state = %s",
            (provider, key, _ACTIVE),
        ).fetchone()
    if row is None:
        failed(provider, "choice", "unknown_account")
        return Unattached(spent.pending, opened.provider, "choice.unknown", provider)
    attached = attach(Id("a", str(row[0])), spent.pending, binding)
    return attached if attached is not None else Declined(provider, False, False, None, "")


def _confirm(
    owner: Id | None, provider: str, spent: "_Spent", reason: str | None, code: str | None, state: str, error: str | None
) -> Back:
    """Повернення kind `delete` (картка 87): `Confirmed`, коли сесія тієї самої вітрини, `state` годиться, а номер
    акаунта — той, що підключено до неї, і passkey у неї досі немає; без сесії — `SIGNED_OUT`; інакше `Unconfirmed`."""
    if owner is None:
        failed(provider, "return", reason or "signed_out", error=error)
        return SIGNED_OUT
    if reason is None and spent.showcase != owner.value:
        reason = "other_showcase"
    refused = Unconfirmed(provider, reason == "provider_error" and error in CANCELLED)
    if reason is not None or not code:
        failed(provider, "return", reason or "code_missing", error=error)
        return refused
    try:
        key = _key(provider, code, state)
    except _Failed as stopped:
        failed(provider, stopped.stage, stopped.reason, stopped.status, stopped.error)
        return refused
    with db.connect() as conn:
        row = conn.execute(
            "SELECT key FROM account_link WHERE showcase = %s AND provider = %s", (owner.value, provider)
        ).fetchone()
        keys = conn.execute("SELECT 1 FROM passkey WHERE showcase = %s LIMIT 1", (owner.value,)).fetchone()
    if row is None or not hmac.compare_digest(str(row[0]), key):
        failed(provider, "delete", "other_account")
        return refused
    if keys is not None:
        failed(provider, "delete", "passkey")
        return refused
    return Confirmed(owner)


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


def _key(provider: str, code: str, state: str) -> str:
    """`key` акаунта за кодом сервісу: HMAC-SHA256 hex від `сервіс:номер` секретом `LINK_KEY`; не вдалося —
    `_Failed`."""
    try:
        link_key = config.secret("LINK_KEY")
    except config.ConfigRefused:
        raise _Failed("config", "secret_missing") from None
    number = _number(provider, code, _nonce(state))
    return hmac.new(link_key.encode("utf-8"), f"{provider}:{number}".encode(), hashlib.sha256).hexdigest()


def _pending_flow(spent: "_Spent") -> Flow | None:
    """Запит `/authorize`, що чекає на вхід: печатка з `pending` (видана разом зі `state`, тож не старша за нього),
    та сама програма, що в рядку, і вона ще активна; інакше None."""
    if spent.client is None:
        return None
    flow = passkey.flow_of(spent.pending)
    return flow if flow is not None and flow.client_id == spent.client else None


def _enter(
    provider: str, key: str, flow: Flow | None, next_path: str, create: bool
) -> passkey.Created | passkey.Session | None:
    """Вхід через сервіс в одній транзакції: вітрина акаунта `key` чи (`create`, картка 88 — людина вибрала «New
    here?…») нова з `account_link` і подіями, тоді код для agent чи сесія сторінок. Акаунта немає, а `create` — ні:
    None, нічого не записано. Вітрина не active чи той самий акаунт паралельно — `_Failed`, нічого не записано."""
    code = ids.secret()
    secret = ""
    inactive = False
    unknown = False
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
            elif not create:
                unknown = True
                raise psycopg.Rollback()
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
        raise _Failed("enter", "account_race") from None  # той самий акаунт щойно створив вітрину іншим входом
    if inactive:
        raise _Failed("enter", "showcase_inactive")
    if unknown:
        return None
    if flow is not None:
        return passkey.Created(flow.redirect_uri, Secret(code), flow.state, owner)
    return passkey.Session(secret, next_path, owner)


def _link(owner: Id, provider: str, key: str) -> str | Twin:
    """Рядок `account_link` і `account.linked` для вітрини сесії: `LINKED`, `TAKEN` чи `REFUSED` (ці два — з рядком
    `failed`); акаунт уже в іншої вітрини active — `Twin` з нею (картка 89)."""
    with db.connect() as conn, db.transaction(conn) as tx:
        result = _linked(tx, owner, provider, key, datetime.now(UTC))
        if result == TAKEN:
            holder = tx.execute(
                "SELECT s.id FROM account_link a JOIN showcase s ON s.id = a.showcase"
                " WHERE a.provider = %s AND a.key = %s AND s.state = %s",
                (provider, key, _ACTIVE),
            ).fetchone()
            if holder is not None:
                return Twin(provider, key, Id("a", str(holder[0])))
    return REFUSED if result == _ANOTHER else result


def _linked(tx: Connection, owner: Id, provider: str, key: str, now: datetime) -> str:
    """Підключення в транзакції `tx` (`link` і, картка 88, `attach`): новий рядок `account_link` і `account.linked`
    чи той самий акаунт уже в цієї вітрини — `LINKED`; акаунт в іншої — `TAKEN`; вітрина не active — `REFUSED`; у неї
    вже інший акаунт цього сервісу — `_ANOTHER`. Кожна відмова — рядок `failed`."""
    # Вітрина ще active: FOR SHARE чекає транзакцію видалення (`auth/delete.py` бере FOR UPDATE).
    alive = tx.execute("SELECT state FROM showcase WHERE id = %s FOR SHARE", (owner.value,)).fetchone()
    if alive is None or alive[0] != _ACTIVE:
        failed(provider, "link", "showcase_inactive")
        return REFUSED
    row = tx.execute(
        "INSERT INTO account_link (showcase, provider, key, at) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT DO NOTHING RETURNING showcase",
        (owner.value, provider, key, now),
    ).fetchone()
    if row is not None:
        append(tx, EventType.ACCOUNT_LINKED, showcase=owner, codes=(Code(provider), Code(key)))
        return LINKED
    holder = tx.execute("SELECT showcase FROM account_link WHERE provider = %s AND key = %s", (provider, key)).fetchone()
    if holder is None:
        failed(provider, "link", "other_account")  # у вітрини вже є інший акаунт цього сервісу
        return _ANOTHER
    if holder[0] == owner.value:
        return LINKED
    failed(provider, "link", "taken")
    return TAKEN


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
    """Рядок `state` (kind, вітрина для `link` і `delete`, програма й `pending` для `signin`) і чому він не годиться (`reason`:
    `state_spent`, `cookie_mismatch`, `state_expired`; None — годиться)."""

    kind: str
    showcase: str | None
    client: str | None
    pending: str
    reason: str | None


def _spend(state: str, provider: str, binding: str) -> _Spent | None:
    """Витратити `state` kind `link`, `signin` чи `delete`: годиться, коли ще не витрачений, виданий цьому cookie
    браузера (для `link` і `delete` — рядку сесії) і не старший за `STATE_LIFETIME`; інакше — з причиною. Немає такого чи він іншого сервісу
    (чи `signin` без `pending`) — None."""
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        row = tx.execute(
            "SELECT kind, showcase, client, resource, challenge, created_at, pending, revoked_at FROM token"
            " WHERE hash = %s AND kind = ANY(%s) FOR UPDATE",
            (ids.digest(state), [LINK_KIND, SIGNIN_KIND, DELETE_KIND, ATTACH_KIND]),
        ).fetchone()
        if row is None:
            return None
        kind, showcase, client, resource, challenge, created_at, pending, revoked_at = row
        if revoked_at is None:
            tx.execute("UPDATE token SET revoked_at = %s WHERE hash = %s", (now, ids.digest(state)))
    if resource != provider or (kind in (SIGNIN_KIND, ATTACH_KIND) and not isinstance(pending, str)):
        return None
    reason = None
    if revoked_at is not None:
        reason = "state_spent"
    elif not isinstance(challenge, str) or not hmac.compare_digest(challenge, ids.digest(binding)):
        reason = "cookie_mismatch"
    elif not isinstance(created_at, datetime) or created_at <= now - STATE_LIFETIME:
        reason = "state_expired"
    return _Spent(
        str(kind),
        showcase if isinstance(showcase, str) else None,
        client if isinstance(client, str) else None,
        pending if isinstance(pending, str) else "",
        reason,
    )


def _number(provider: str, code: str, nonce: str) -> str:
    """Постійний номер акаунта в сервісі за кодом; token живе лише тут. `nonce` — лише для Google. Не вдалося —
    `_Failed` з кроком `token` (обмін коду), `user` (запит номера) чи `id_token` (Google) і причиною."""
    identifier = client_id(provider)
    try:
        secret = config.secret(_SERVICES[provider].secret)
    except config.ConfigRefused:
        raise _Failed("config", "secret_missing") from None
    redirect = _redirect(provider)
    stage = "token"
    try:
        with httpx.Client(follow_redirects=False, trust_env=False, timeout=FETCH_SECONDS) as http:
            if provider == GOOGLE:
                answer = _token(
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
                return _google_sub(_field(answer, "id_token", "token", "token_shape"), identifier, nonce)
            if provider == GITHUB:
                answer = _token(
                    http.post(
                        _GITHUB_TOKEN,
                        data={"client_id": identifier, "client_secret": secret, "code": code, "redirect_uri": redirect},
                        headers={"Accept": "application/json"},
                    )
                )
                access = _field(answer, "access_token", "token", "token_shape")
                stage = "user"
                user = _user(
                    http.get(
                        _GITHUB_USER,
                        headers={"Authorization": "Bearer " + access, "Accept": "application/vnd.github+json"},
                    )
                )
                return _field(user, "id", "user", "number_missing")
            if provider == LINKEDIN:
                answer = _token(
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
                access = _field(answer, "access_token", "token", "token_shape")
                stage = "user"
                user = _user(http.get(_LINKEDIN_USERINFO, headers={"Authorization": "Bearer " + access}))
                return _field(user, "sub", "user", "number_missing")
            if provider == FACEBOOK:
                answer = _token(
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
                access = _field(answer, "access_token", "token", "token_shape")
                stage = "user"
                user = _user(http.get(_FACEBOOK_ME, params={"fields": "id", "access_token": access}))
                return _field(user, "id", "user", "number_missing")
            answer = _token(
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
            return _field(answer, "user_id", "token", "number_missing")
    except (httpx.HTTPError, OSError):
        raise _Failed(stage, "network") from None
    except ValueError:
        raise _Failed(stage, f"{stage}_shape") from None


def _google_sub(id_token: str, identifier: str, nonce: str) -> str:
    """`sub` з ID token Google (JWT: три частини base64url через крапку; див. опис модуля — підпис не перевіряється).
    Token не того виду — `token_shape`, `iss` не Google — `id_token_iss`, `aud` не ця програма — `id_token_aud`,
    `nonce` не той — `id_token_nonce`, без `sub` — `number_missing` (усі — `_Failed` з кроком `id_token`)."""
    parts = id_token.split(".")
    if len(parts) != 3:
        raise _Failed("id_token", "token_shape")
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (binascii.Error, ValueError):
        raise _Failed("id_token", "token_shape") from None
    if not isinstance(claims, dict):
        raise _Failed("id_token", "token_shape")
    if claims.get("iss") not in _GOOGLE_ISSUERS:
        raise _Failed("id_token", "id_token_iss")
    if claims.get("aud") != identifier:
        raise _Failed("id_token", "id_token_aud")
    if not isinstance(claims.get("nonce"), str) or not hmac.compare_digest(claims["nonce"], nonce):
        raise _Failed("id_token", "id_token_nonce")
    return _field(claims, "sub", "id_token", "number_missing")


def _body(response: httpx.Response) -> object:
    """Тіло JSON відповіді; не JSON — None."""
    try:
        return response.json()
    except ValueError:
        return None


def _token(response: httpx.Response) -> dict[str, object]:
    """Відповідь token endpoint: не 200 чи з полем `error` (GitHub відмовляє з 200) — `token_status` з кодом HTTP і
    `error`; не JSON-об'єкт — `token_shape`."""
    body = _body(response)
    error = body.get("error") if isinstance(body, dict) else None
    if response.status_code != 200 or error is not None:
        raise _Failed("token", "token_status", response.status_code, error)
    if not isinstance(body, dict):
        raise _Failed("token", "token_shape")
    return body


def _user(response: httpx.Response) -> dict[str, object]:
    """Відповідь запиту номера: не 200 — `user_status` з кодом HTTP; не JSON-об'єкт — `user_shape`."""
    if response.status_code != 200:
        raise _Failed("user", "user_status", response.status_code)
    body = _body(response)
    if not isinstance(body, dict):
        raise _Failed("user", "user_shape")
    return body


def _field(body: dict[str, object], name: str, stage: str, reason: str) -> str:
    """Рядок поля `name` (число — його цифри); немає, порожнє чи не з видимих знаків ASCII — `_Failed(stage,
    reason)`."""
    value = body.get(name)
    if isinstance(value, bool) or not isinstance(value, str | int):
        raise _Failed(stage, reason)
    text = str(value)
    if not text or not text.isascii() or not text.isprintable():
        raise _Failed(stage, reason)
    return text
