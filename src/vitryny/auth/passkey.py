"""Створення вітрини passkey-ем (Docs/flow.md, «Що роблять програми», кроки 4–5).

`options` (`POST /passkey/new/options`, форма з `flow`): параметри WebAuthn для телефона з
`generate_registration_options` — rp id — хост `BASE_URL`, rp name «Connect by Interests», `user.name` і
`user.display_name` — номер вітрини a-…, виданий тут, а записаний лише після перевірки; resident key і user
verification required, ES256 і RS256, attestation none; `user.id` — 32 випадкові байти. Challenge, номер,
`user.id` (`user`) і sha256 печатки `flow` лягають у печатку `ceremony` (`auth/flow.py: seal_payload`, 10 хвилин) —
у базі до перевірки нічого немає.

`new` (`POST /passkey/new`, форма з `flow`, `ceremony`, `credential`): `verify_registration_response` з origin
`BASE_URL` і rp id — хост. Добре — в одній транзакції вітрина (active, `user_handle` — `user.id` з печатки), passkey
(лише відкритий ключ COSE, `sign_count` і `backed_up` — чи ключ синхронізується), події `showcase.created` і `passkey.added` (лише a-), одноразовий код (у `token` — sha256, kind
code, програма, адреса, `resource`, PKCE challenge із `flow`). Погано — None: сторінка `rejection`, нічого не
створено. Та сама церемонія вдруге — той самий номер вітрини, тож запис відкидає база (`UniqueViolation`).

Вхід до наявної вітрини (Docs/flow.md, «Інші варіанти»: вітрина вже є):
`existing_options` (`POST /passkey/existing/options`, форма з `flow`): `generate_authentication_options` — rp id —
хост `BASE_URL`, `allowCredentials` порожній (passkey сам знає вітрину), user verification required. Challenge і
sha256 печатки `flow` — у печатці `ceremony` (10 хвилин); у базі нічого.

`existing` (`POST /passkey/existing`, форма з `flow`, `ceremony`, `credential`): passkey за `credential_id`
активної вітрини → `verify_authentication_response` з його відкритим ключем і `sign_count`, origin `BASE_URL`.
Добре — в одній транзакції новий `sign_count` і `backed_up` (лише якщо в базі ще старий лічильник: дві однакові
відповіді разом не пройдуть) і одноразовий код для тієї самої вітрини й нової програми. Рядка passkey немає —
`Missing`, вітрина не active — `Inactive`, поганий підпис чи печатка — None; на сторінці всі три — «Вхід не
вдався» (`rejection`), нічого не створено. Подій тут немає: `token.issued` пише `/token`.

`known` (`POST /passkey/existing/known`, форма рівно `flow` і `credential` — id ключа base64url): чи є рядок
passkey з таким `credential_id` — `{"known": так|ні}`; ні лише тоді, коли рядка немає. Скрипт сторінки питає це
перед тим, як надіслати форму, і на «ні» каже телефону, що ключа більше немає (`signalUnknownCredential`).
Печатка `flow` не годиться — None (400 `rejection`). Нічого не пише.

Сторінки під ключем (картка 18; `pages/session.py`, `pages/agents.py`):
`signin_ceremony(next)` — параметри входу для `GET /signin`: challenge і перевірена адреса повернення — у печатці
(10 хвилин, свій набір ключів), у базі нічого. `signin` (`POST /signin`, форма рівно `ceremony` і `credential`) —
та сама перевірка підпису, що в `existing` (`_verified`), і в одній транзакції новий `sign_count`, `backed_up` і
сесія kind page (`auth/session.py: issue`); не вдалося — `Unsigned` з адресою повернення з печатки. Картка 88:
`signin_ceremony(next, adding)` кладе в печатку (свій набір ключів) печатку незнайомого акаунта замість `next`; тоді
`signin` сесії не видає — новий лічильник і `Proved` (вітрина ключа й `adding`) для `auth/accounts.py: attach`.
`add_ceremony(вітрина)` — параметри ще одного ключа тієї самої вітрини: `user.id` — `showcase.user_handle`,
`excludeCredentials` — її ключі; без `user_handle` — None. `add(вітрина, форма)` (`POST /passkey/add` із сесії) —
печатка тієї самої вітрини, `verify_registration_response`, рядок passkey і `passkey.added` в одній транзакції.

Видалення вітрини (картка 56; `pages/delete.py`): `delete_ceremony(вітрина)` — параметри
`navigator.credentials.get` для `POST /showcase/delete/options`: challenge і номер вітрини — у печатці свого набору
ключів (10 хвилин; печатку входу чи другого ключа сюди не підкласти), у базі нічого. `delete_signed(вітрина,
ceremony, credential)` — та сама перевірка підпису, що в `signin` (`_verified`), а ключ мусить належати саме цій
вітрині: ключ іншої — None. Нічого не пише: лічильник не пересувається, бо рядки passkey стирає саме видалення.

Картка у віконці MCP Apps (картка 57; `pages/view.py: data`): `view_ceremony(рядок)` — параметри
`navigator.credentials.get` для `POST /v/РЯДОК/data/options`: challenge і sha256 рядка `/v/…` — у печатці свого набору
ключів (10 хвилин), у базі нічого. `view_signed(рядок, ceremony, credential)` — та сама перевірка підпису, що в
`signin` (`_verified`), ключ будь-якої активної вітрини, і новий `sign_count` поверх старого; сесії не видає.

Код для Muse (картка 20; `pages/muse.py`): ті самі чотири кроки на `/connect/new/options`, `/connect/new`,
`/connect/existing/options`, `/connect/existing/known` і `/connect/existing` — `connect_options`, `connect_new`,
`connect_existing_options`, `connect_known`, `connect_existing`. Поле `flow` — печатка з позначкою `connect`
(`connect_seal`, 10 хвилин; програми OAuth, адреси повернення й PKCE немає), а печатки церемоній мають поле
`connect` замість `flow` — свої набори ключів: печатку OAuth сюди не підкласти, і навпаки. Перевірки ті самі; у
тій самій транзакції замість одноразового коду — код для Muse (`auth/token.py: key`): `Keyed` з номерами a-, k- і
самим кодом. Удруге та сама церемонія не пройде (номер вітрини чи лічильник).
"""

import base64
import binascii
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from urllib.parse import parse_qsl

import psycopg
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import parse_authentication_credential_json
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialCreationOptions,
    PublicKeyCredentialRequestOptions,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from vitryny.auth import session, token
from vitryny.auth.authorize import Flow, still_valid
from vitryny.auth.flow import seal_payload, unseal, unseal_payload
from vitryny.auth.refusal import Refusal
from vitryny.base import ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Flag, Host, Id, Link, Num, Sealed, Secret
from vitryny.store import db

FORM_MAX = 65536  # байтів: форма з відповіддю телефона (RSA-ключ і attestation — кілька КБ)
CODE_KIND = "code"
_STATE = "active"
_SHOWCASE = "a"
_ALGS = [COSEAlgorithmIdentifier.ECDSA_SHA_256, COSEAlgorithmIdentifier.RSASSA_PKCS1_v1_5_SHA_256]
_ALG_LIMIT = 65536  # COSE alg — ціле зі знаком; наші −7 і −257
_TIMEOUT_HI = 600_000  # мілісекунд: довше, ніж живе печатка, телефон чекати не має
_CEREMONY = frozenset({"challenge", "showcase", "user", "flow", "issued_at"})
_CREDENTIAL_ID = re.compile(r"[A-Za-z0-9_-]{1,1366}")  # base64url до 1023 байтів (WebAuthn: id до 1023)
_EXISTING = frozenset({"challenge", "flow", "issued_at"})  # інший набір: печатку створення сюди не підкласти
_SIGNIN = frozenset({"challenge", "next", "issued_at"})  # вхід на сторінки під ключем (картка 18)
_ADDING = frozenset({"challenge", "adding", "issued_at"})  # вхід, щоб додати незнайомий акаунт (картка 88)
_ADD = frozenset({"challenge", "owner", "issued_at"})  # ще один ключ тієї самої вітрини (картка 18)
_DELETE = frozenset({"challenge", "erase", "issued_at"})  # свіжий ключ для видалення вітрини (картка 56)
_VIEW = frozenset({"challenge", "view", "issued_at"})  # картка у віконці MCP Apps (картка 57)
_CONNECT = frozenset({"connect", "issued_at"})  # поле `flow` сторінки `/connect` (картка 20): лише позначка
_FLOW_KEY, _CONNECT_KEY = "flow", "connect"  # чим печатка церемонії прив'язана до сторінки: OAuth чи `/connect`
_FIXED = {
    "public-key": "webauthn.type.public_key",
    "required": "webauthn.required",
    "none": "webauthn.attestation.none",
}


@dataclass(frozen=True)
class Created:
    """Вітрину створено: куди повернути людину з кодом і `state` програми."""

    redirect: Echo
    code: Secret
    state: Echo | None
    showcase: Id


@dataclass(frozen=True)
class Missing:
    """Рядка passkey з таким `credential_id` немає: сторінка `rejection`, скрипт уже сказав «ключ не працює»."""


@dataclass(frozen=True)
class Inactive:
    """Passkey є, але його вітрина не active: сторінка `rejection`."""


@dataclass(frozen=True)
class Keyed:
    """Код для Muse видано: сам код (показати один раз), вітрина й нова програма kind key."""

    key: Secret
    showcase: Id
    client: Id


def connect_seal() -> str:
    """Печатка поля `flow` сторінки `/connect`: позначка `connect` і час видачі (діє `LIFETIME`)."""
    return seal_payload({_CONNECT_KEY: True}).value


def options(body: bytes) -> Value | None:
    """Параметри створення passkey і печатка `ceremony`; печатка `flow` не годиться чи програми вже немає — None."""
    return _options(body, False)


def connect_options(body: bytes) -> Value | None:
    """`POST /connect/new/options`: як `options`, для печатки `/connect`."""
    return _options(body, True)


def _options(body: bytes, connect: bool) -> Value | None:
    fields = form_fields(body, ("flow",))
    if fields is None or not _begun(fields["flow"], connect):
        return None
    showcase = ids.new(_SHOWCASE)
    challenge = ids.secret()
    user = ids.secret()
    made = generate_registration_options(
        rp_id=Host().name,
        rp_name=Fixed("webauthn.rp.name").text,
        user_name=showcase,
        user_display_name=showcase,
        user_id=_unb64(user),
        challenge=_unb64(challenge),
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            require_resident_key=True,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        supported_pub_key_algs=_ALGS,
    )
    ceremony = seal_payload(
        {"challenge": challenge, "showcase": showcase, "user": user, _bound(connect): ids.digest(fields["flow"])}
    )
    return {"options": _record(made), "ceremony": ceremony}


@dataclass(frozen=True)
class _Registered:
    """Відповідь телефона на створення перевірено: нова вітрина, її user handle, ключ і `Flow` (для `/connect` —
    None)."""

    showcase: Id
    handle: str
    credential_id: str
    public_key: bytes
    sign_count: int
    backed_up: bool
    flow: Flow | None


def new(body: bytes) -> Created | None:
    """Перевіряє відповідь телефона й створює вітрину, passkey, події й код в одній транзакції; погано — None."""
    checked = _registered(body, False)
    if checked is None or checked.flow is None:
        return None
    flow = checked.flow
    code = ids.secret()
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            # Час — уже в транзакції: created_at вітрини й `at` її події розходяться менш ніж на секунду (replay).
            now = datetime.now(UTC)
            _store(tx, checked, now)
            write_code(tx, code, checked.showcase, flow, now)
    except psycopg.errors.UniqueViolation:
        return None
    return Created(flow.redirect_uri, Secret(code), flow.state, checked.showcase)


def connect_new(body: bytes) -> Keyed | None:
    """`POST /connect/new`: та сама перевірка й вітрина, що в `new`, а в тій самій транзакції — код для Muse."""
    checked = _registered(body, True)
    if checked is None:
        return None
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            now = datetime.now(UTC)
            _store(tx, checked, now)
            program, key = token.key(tx, checked.showcase, now)
    except psycopg.errors.UniqueViolation:
        return None
    return Keyed(key, checked.showcase, program)


def _registered(body: bytes, connect: bool) -> _Registered | None:
    """Форма рівно `flow`, `ceremony`, `credential`: печатки свого виду й `verify_registration_response`. Нічого не
    пише; погано — None."""
    fields = form_fields(body, ("flow", "ceremony", "credential"))
    opened = None if fields is None else _opened(fields["flow"], connect)
    if fields is None or opened is None:
        return None
    flow = opened if isinstance(opened, Flow) else None
    keys = frozenset(_CEREMONY - {_FLOW_KEY} | {_bound(connect)})
    ceremony = unseal_payload(fields["ceremony"], keys)
    if ceremony is None or ceremony[_bound(connect)] != ids.digest(fields["flow"]):
        return None
    challenge, showcase, user = ceremony["challenge"], ceremony["showcase"], ceremony["user"]
    if not isinstance(challenge, str) or not isinstance(showcase, str) or not isinstance(user, str):
        return None
    try:
        expected = _unb64(Secret(challenge).value)
        handle = Secret(user).value
        number = Id(_SHOWCASE, showcase)
    except ValueError:
        return None
    try:
        verified = verify_registration_response(
            credential=fields["credential"],
            expected_challenge=expected,
            expected_rp_id=Host().name,
            expected_origin=Link("").url,
            require_user_presence=True,
            require_user_verification=True,
            supported_pub_key_algs=_ALGS,
        )
    except WebAuthnException:
        return None
    return _Registered(
        number,
        handle,
        _b64(verified.credential_id),
        verified.credential_public_key,
        verified.sign_count,
        verified.credential_backed_up,
        flow,
    )


def _store(tx: psycopg.Connection[tuple[object, ...]], checked: _Registered, now: datetime) -> None:
    """Вітрина (active, user handle), її passkey і події `showcase.created` та `passkey.added` у транзакції `tx`."""
    number = checked.showcase
    tx.execute(
        "INSERT INTO showcase (id, created_at, state, user_handle) VALUES (%s, %s, %s, %s)",
        (number.value, now, _STATE, checked.handle),
    )
    tx.execute(
        "INSERT INTO passkey (credential_id, showcase, public_key, sign_count, created_at, backed_up)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (checked.credential_id, number.value, checked.public_key, checked.sign_count, now, checked.backed_up),
    )
    append(tx, EventType.SHOWCASE_CREATED, showcase=number)
    append(tx, EventType.PASSKEY_ADDED, showcase=number)


def existing_options(body: bytes) -> Value | None:
    """Параметри входу passkey-ем і печатка `ceremony`; печатка `flow` не годиться чи програми вже немає — None."""
    return _existing_options(body, False)


def connect_existing_options(body: bytes) -> Value | None:
    """`POST /connect/existing/options`: як `existing_options`, для печатки `/connect`."""
    return _existing_options(body, True)


def _existing_options(body: bytes, connect: bool) -> Value | None:
    fields = form_fields(body, ("flow",))
    if fields is None or not _begun(fields["flow"], connect):
        return None
    challenge = ids.secret()
    made = generate_authentication_options(
        rp_id=Host().name,
        challenge=_unb64(challenge),
        allow_credentials=[],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    ceremony = seal_payload({"challenge": challenge, _bound(connect): ids.digest(fields["flow"])})
    return {"options": _request(made), "ceremony": ceremony}


def known(body: bytes) -> Value | None:
    """`{"known": так|ні}` — чи є рядок passkey з цим `credential_id`; печатка `flow` чи форма не годиться — None."""
    return _known(body, False)


def connect_known(body: bytes) -> Value | None:
    """`POST /connect/existing/known`: як `known`, для печатки `/connect`."""
    return _known(body, True)


def _known(body: bytes, connect: bool) -> Value | None:
    fields = form_fields(body, ("flow", "credential"))
    if fields is None or _CREDENTIAL_ID.fullmatch(fields["credential"]) is None:
        return None
    if not _begun(fields["flow"], connect):
        return None
    with db.connect() as conn:
        row = conn.execute("SELECT 1 FROM passkey WHERE credential_id = %s", (fields["credential"],)).fetchone()
    return {"known": Flag(row is not None)}


def existing(body: bytes) -> Created | Missing | Inactive | None:
    """Перевіряє підпис passkey вітрини, пише `sign_count`, `backed_up` і код; рядка немає — `Missing`, вітрина не
    active — `Inactive`, погано — None."""
    entered = _entered(body, False)
    if not isinstance(entered, tuple):
        return entered
    verified, flow = entered
    if flow is None:
        return None
    code = ids.secret()
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = _counted(tx, verified)
        if moved:
            write_code(tx, code, verified.showcase, flow, now)
    if not moved:
        return None
    return Created(flow.redirect_uri, Secret(code), flow.state, verified.showcase)


def connect_existing(body: bytes) -> Keyed | Missing | Inactive | None:
    """`POST /connect/existing`: та сама перевірка, що в `existing`; у тій самій транзакції, що й новий лічильник, —
    код для Muse тій самій вітрині."""
    entered = _entered(body, True)
    if not isinstance(entered, tuple):
        return entered
    verified = entered[0]
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = _counted(tx, verified)
        if not moved:
            raise psycopg.Rollback()
        program, key = token.key(tx, verified.showcase, datetime.now(UTC))
    if not moved:
        return None
    return Keyed(key, verified.showcase, program)


def _entered(body: bytes, connect: bool) -> tuple["_Verified", Flow | None] | Missing | Inactive | None:
    """Форма рівно `flow`, `ceremony`, `credential`: печатки свого виду й підпис (`_verified`); нічого не пише."""
    fields = form_fields(body, ("flow", "ceremony", "credential"))
    opened = None if fields is None else _opened(fields["flow"], connect)
    if fields is None or opened is None:
        return None
    flow = opened if isinstance(opened, Flow) else None
    keys = frozenset(_EXISTING - {_FLOW_KEY} | {_bound(connect)})
    ceremony = unseal_payload(fields["ceremony"], keys)
    if ceremony is None or ceremony[_bound(connect)] != ids.digest(fields["flow"]):
        return None
    verified = _verified(fields["credential"], ceremony["challenge"])
    if not isinstance(verified, _Verified):
        return verified
    return verified, flow


@dataclass(frozen=True)
class Ceremony:
    """Параметри для сторінки під ключем: challenge (base64url), rp id, timeout у мілісекундах і печатка."""

    challenge: str
    rp_id: str
    timeout: int
    sealed: str


@dataclass(frozen=True)
class Session:
    """Вхід на сторінки під ключем удався: рядок сесії для cookie, куди повернути людину і чия вітрина."""

    secret: str
    next: str
    showcase: Id


def signin_ceremony(next_path: str, adding: str | None = None) -> Ceremony:
    """Параметри входу на сторінки під ключем (`GET /signin`): `allowCredentials` порожній, user verification
    required; challenge і `next_path` (вже перевірений `pages/session.py`) — у печатці, у базі нічого. `adding` —
    печатка незнайомого акаунта (картка 88, сторінка «Sign in to add …»): тоді в печатці вона замість `next` (свій
    набір ключів)."""
    challenge = ids.secret()
    made = generate_authentication_options(
        rp_id=Host().name,
        challenge=_unb64(challenge),
        allow_credentials=[],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    fields: dict[str, object] = {"challenge": challenge, "next": next_path}
    if adding is not None:
        fields = {"challenge": challenge, "adding": adding}
    sealed = seal_payload(fields)
    return Ceremony(challenge, Host().name, int(made.timeout or 0), sealed.value)


@dataclass(frozen=True)
class Unsigned:
    """Вхід на сторінки під ключем не вдався: куди мала повернути печатка (порожньо — печатки не розібрано), чи
    сервер не знає ключа (`absence`, інакше `rejection`) і печатка незнайомого акаунта (картка 88; порожньо — вхід
    звичайний)."""

    next: str
    missing: bool
    adding: str = ""


@dataclass(frozen=True)
class Proved:
    """Вхід passkey-ем, щоб додати незнайомий акаунт (картка 88), удався: вітрина ключа (лічильник уже пересунуто)
    і печатка незнайомого акаунта — далі `auth/accounts.py: attach`."""

    showcase: Id
    adding: str


def signin(body: bytes) -> Session | Unsigned | Proved:
    """`POST /signin` (форма рівно `ceremony` і `credential`): та сама перевірка, що в `existing`; добре — в одній
    транзакції новий `sign_count`, `backed_up` і сесія kind page (`auth/session.py: issue`). Інакше `Unsigned` з
    адресою повернення з печатки (щоб друга спроба повела туди само): рядка passkey немає — `missing`; вітрина не
    active, поганий підпис, печатка чи форма — ні. Печатка з `adding` (картка 88): добре — новий лічильник і `Proved`
    без сесії; не вдалося — `Unsigned` з тією самою `adding`."""
    fields = form_fields(body, ("ceremony", "credential"))
    if fields is None:
        return Unsigned("", False)
    adding = unseal_payload(fields["ceremony"], _ADDING)
    if adding is not None and isinstance(adding["adding"], str):
        return _proved(fields["credential"], adding["challenge"], adding["adding"])
    ceremony = unseal_payload(fields["ceremony"], _SIGNIN)
    if ceremony is None or not isinstance(ceremony["next"], str):
        return Unsigned("", False)
    back = ceremony["next"]
    verified = _verified(fields["credential"], ceremony["challenge"])
    if not isinstance(verified, _Verified):
        return Unsigned(back, isinstance(verified, Missing))
    now = datetime.now(UTC)
    secret = ""
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = _counted(tx, verified)
        if moved:
            secret = session.issue(tx, verified.showcase, now)
    if not moved:
        return Unsigned(back, False)
    return Session(secret, back, verified.showcase)


def _proved(credential: str, challenge: object, adding: str) -> Proved | Unsigned:
    """Підпис ключа для `signin` з `adding` (картка 88): добре — новий `sign_count` і `backed_up` (поверх старого) і
    `Proved`; інакше `Unsigned` з `adding`."""
    verified = _verified(credential, challenge)
    if not isinstance(verified, _Verified):
        return Unsigned("", isinstance(verified, Missing), adding)
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = _counted(tx, verified)
    return Proved(verified.showcase, adding) if moved else Unsigned("", False, adding)


@dataclass(frozen=True)
class AddCeremony:
    """Параметри другого ключа тієї самої вітрини: як `Ceremony`, ще `user.id` (base64url) і ключі вітрини для
    `excludeCredentials`."""

    ceremony: Ceremony
    user: str
    name: str
    exclude: tuple[str, ...]


def add_ceremony(owner: Id, exclude: tuple[str, ...]) -> AddCeremony | None:
    """Параметри `navigator.credentials.create` для ще одного ключа вітрини `owner` (сторінка «Your apps»):
    `user.id` — `showcase.user_handle`, `excludeCredentials` — `exclude` (ключі вітрини,
    `auth/session.py: keys`); challenge і вітрина — у печатці.
    Вітрини без `user_handle` (створені до картки 10a) чи не active — None: кнопки тоді немає."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT user_handle FROM showcase WHERE id = %s AND state = %s", (owner.value, _STATE)
        ).fetchone()
    handle = row[0] if row is not None else None
    if not isinstance(handle, str):
        return None
    try:
        user = _unb64(Secret(handle).value)
    except ValueError:
        return None
    challenge = ids.secret()
    made = generate_registration_options(
        rp_id=Host().name,
        rp_name=Fixed("webauthn.rp.name").text,
        user_name=owner.value,
        user_display_name=owner.value,
        user_id=user,
        challenge=_unb64(challenge),
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            require_resident_key=True,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        supported_pub_key_algs=_ALGS,
    )
    sealed = seal_payload({"challenge": challenge, "owner": owner.value})
    ceremony = Ceremony(challenge, Host().name, int(made.timeout or 0), sealed.value)
    return AddCeremony(ceremony, handle, owner.value, exclude)


def add(owner: Id, body: bytes) -> bool:
    """`POST /passkey/add` (форма рівно `ceremony` і `credential`) від сесії вітрини `owner`: печатка цієї самої
    вітрини, `verify_registration_response` як у `new`; добре — в одній транзакції рядок passkey тієї самої вітрини і
    подія `passkey.added`. Інакше (і той самий ключ удруге — `UniqueViolation`) — False, нічого не записано."""
    fields = form_fields(body, ("ceremony", "credential"))
    if fields is None:
        return False
    ceremony = unseal_payload(fields["ceremony"], _ADD)
    if ceremony is None or ceremony["owner"] != owner.value or not isinstance(ceremony["challenge"], str):
        return False
    try:
        expected = _unb64(Secret(ceremony["challenge"]).value)
        verified = verify_registration_response(
            credential=fields["credential"],
            expected_challenge=expected,
            expected_rp_id=Host().name,
            expected_origin=Link("").url,
            require_user_presence=True,
            require_user_verification=True,
            supported_pub_key_algs=_ALGS,
        )
    except (WebAuthnException, ValueError):
        return False
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            now = datetime.now(UTC)
            added = tx.execute(
                "INSERT INTO passkey (credential_id, showcase, public_key, sign_count, created_at, backed_up)"
                " SELECT %s, id, %s, %s, %s, %s FROM showcase WHERE id = %s AND state = %s",
                (
                    _b64(verified.credential_id),
                    verified.credential_public_key,
                    verified.sign_count,
                    now,
                    verified.credential_backed_up,
                    owner.value,
                    _STATE,
                ),
            ).rowcount
            if added != 1:
                raise psycopg.Rollback()
            append(tx, EventType.PASSKEY_ADDED, showcase=owner)
    except psycopg.errors.UniqueViolation:
        return False
    return added == 1


def delete_ceremony(owner: Id) -> Ceremony:
    """Параметри свіжого входу для видалення вітрини `owner`: user verification required; challenge і вітрина — у
    печатці, у базі нічого. `allowCredentials` — ключі вітрини: їх сторінка кладе сама (`auth/session.py: keys`)."""
    challenge = ids.secret()
    made = generate_authentication_options(
        rp_id=Host().name,
        challenge=_unb64(challenge),
        allow_credentials=[],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    sealed = seal_payload({"challenge": challenge, "erase": owner.value})
    return Ceremony(challenge, Host().name, int(made.timeout or 0), sealed.value)


@dataclass(frozen=True)
class Fresh:
    """Свіжий підпис ключа вітрини, яку видаляють, перевірено."""

    showcase: Id


def delete_signed(owner: Id, ceremony: str, credential: str) -> Fresh | Missing | None:
    """Відповідь телефона на свіжий вхід для видалення: печатка `delete_ceremony` цієї самої вітрини й підпис
    (`_verified`) ключа цієї самої вітрини. Рядка passkey немає — `Missing`; печатка, підпис, вітрина не active чи
    ключ іншої вітрини — None. Нічого не пише."""
    payload = unseal_payload(ceremony, _DELETE)
    if payload is None or payload["erase"] != owner.value:
        return None
    verified = _verified(credential, payload["challenge"])
    if isinstance(verified, Missing):
        return verified
    if not isinstance(verified, _Verified) or verified.showcase != owner:
        return None
    return Fresh(owner)


def view_ceremony(view: str) -> Ceremony:
    """Параметри входу для картки у віконці (картка 57, `POST /v/РЯДОК/data/options`): user verification required,
    `allowCredentials` порожній (ключ будь-якої вітрини); challenge і sha256 рядка `view` — у печатці свого набору
    ключів (10 хвилин; печатку входу чи видалення сюди не підкласти), у базі нічого."""
    challenge = ids.secret()
    made = generate_authentication_options(
        rp_id=Host().name,
        challenge=_unb64(challenge),
        allow_credentials=[],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    sealed = seal_payload({"challenge": challenge, "view": ids.digest(view)})
    return Ceremony(challenge, Host().name, int(made.timeout or 0), sealed.value)


def view_signed(view: str, ceremony: str, credential: str) -> Id | Missing | None:
    """Відповідь passkey для картки у віконці (картка 57): печатка `view_ceremony` того самого рядка `view` і
    підпис (`_verified`) ключа будь-якої активної вітрини; добре — новий `sign_count` і `backed_up` (лише поверх
    старого: та сама відповідь вдруге не пройде) і номер вітрини. Рядка passkey немає — `Missing`; печатка, підпис,
    вітрина не active чи лічильник — None. Сесії не видає."""
    payload = unseal_payload(ceremony, _VIEW)
    if payload is None or payload["view"] != ids.digest(view):
        return None
    verified = _verified(credential, payload["challenge"])
    if isinstance(verified, Missing):
        return verified
    if not isinstance(verified, _Verified):
        return None
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = _counted(tx, verified)
    return verified.showcase if moved else None


def delete_options(ceremony: Ceremony) -> Value:
    """Запис для `POST /showcase/delete/options` (і `POST /v/РЯДОК/data/options`, картка 57): challenge, timeout, rp
    id, user verification і печатка.
    `allowCredentials` тут порожній: id ключів — не значення `out`, їх дає сторінка (`data-allow`)."""
    return {
        "options": {
            "challenge": Secret(ceremony.challenge),
            "timeout": Num(ceremony.timeout, 1, _TIMEOUT_HI),
            "rpId": Host(),
            "allowCredentials": (),
            "userVerification": _fixed(UserVerificationRequirement.REQUIRED),
        },
        "ceremony": Sealed(ceremony.sealed),
    }


@dataclass(frozen=True)
class _Verified:
    """Підпис passkey перевірено: вітрина, ключ, лічильник у базі до входу й новий, чи ключ синхронізується."""

    showcase: Id
    credential_id: str
    count: int
    new_count: int
    backed_up: bool


def _verified(text: str, challenge: object) -> _Verified | Missing | Inactive | None:
    """Відповідь телефона на вхід (`credential`) проти challenge печатки: рядок passkey за `credential_id` активної
    вітрини, `verify_authentication_response` з його відкритим ключем і `sign_count`, origin `BASE_URL`. Нічого не
    пише. Рядка немає — `Missing`, вітрина не active — `Inactive`, погано — None."""
    if not isinstance(challenge, str):
        return None
    try:
        expected = _unb64(Secret(challenge).value)
        credential = parse_authentication_credential_json(text)
    except (WebAuthnException, ValueError):
        return None
    credential_id = _b64(credential.raw_id)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT p.showcase, p.public_key, p.sign_count, s.state FROM passkey p JOIN showcase s ON s.id = p.showcase"
            " WHERE p.credential_id = %s",
            (credential_id,),
        ).fetchone()
    if row is None:
        return Missing()
    owner, public_key, count, showcase_state = row
    if showcase_state != _STATE:
        return Inactive()
    if not isinstance(public_key, bytes) or not isinstance(count, int):
        return None
    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=expected,
            expected_rp_id=Host().name,
            expected_origin=Link("").url,
            credential_public_key=public_key,
            credential_current_sign_count=count,
            require_user_verification=True,
        )
        number = Id(_SHOWCASE, str(owner))
    except (WebAuthnException, ValueError):
        return None
    return _Verified(number, credential_id, count, verified.new_sign_count, verified.credential_backed_up)


def _counted(tx: psycopg.Connection[tuple[object, ...]], verified: _Verified) -> bool:
    """Новий `sign_count` і `backed_up` — лише якщо в базі ще старий лічильник: дві однакові відповіді разом не
    пройдуть. Не вийшло — False (транзакцію тоді не пишемо далі)."""
    moved = tx.execute(
        "UPDATE passkey SET sign_count = %s, backed_up = %s WHERE credential_id = %s AND sign_count = %s",
        (verified.new_count, verified.backed_up, verified.credential_id, verified.count),
    ).rowcount
    return moved == 1


def write_code(tx: psycopg.Connection[tuple[object, ...]], code: str, showcase: Id, flow: Flow, now: datetime) -> None:
    """Рядок одноразового коду в `token`: sha256, kind code, вітрина, програма, адреса, `resource`, PKCE challenge."""
    tx.execute(
        "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
        " last_seen, calls, revoked_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NULL, 0, NULL)",
        (
            ids.digest(code),
            CODE_KIND,
            showcase.value,
            flow.client_id,
            Link("/mcp").url,
            flow.code_challenge,
            flow.redirect_uri.value,
            now,
        ),
    )


def _bound(connect: bool) -> str:
    """Ключ печатки церемонії, що прив'язує її до сторінки: `connect` для `/connect`, `flow` для OAuth."""
    return _CONNECT_KEY if connect else _FLOW_KEY


@dataclass(frozen=True)
class _Connect:
    """Печатка поля `flow` сторінки `/connect` годиться."""


def _opened(sealed: str, connect: bool) -> Flow | _Connect | None:
    """Печатка поля `flow`: для `/connect` — позначка `connect`, не старша за 10 хвилин (`_Connect`); для OAuth —
    `flow_of` (програма ще активна). Не годиться — None."""
    if not connect:
        return flow_of(sealed)
    payload = unseal_payload(sealed, _CONNECT)
    return _Connect() if payload is not None and payload[_CONNECT_KEY] is True else None


def _begun(sealed: str, connect: bool) -> bool:
    return _opened(sealed, connect) is not None


def flow_of(sealed: str) -> Flow | None:
    """`Flow` з печатки, якщо програма ще активна й адреса ще з реєстрації; інакше None."""
    flow = unseal(sealed)
    if isinstance(flow, Refusal) or not still_valid(flow):
        return None
    return flow


def form_fields(body: bytes, names: tuple[str, ...]) -> dict[str, str] | None:
    """Форма `application/x-www-form-urlencoded`: точно поля `names`, кожне раз; інше, повтор чи не ASCII — None."""
    if len(body) > FORM_MAX:
        return None
    try:
        pairs = parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=len(names))
    except (UnicodeDecodeError, ValueError):
        return None
    fields = dict(pairs)
    if len(pairs) != len(names) or set(fields) != set(names):
        return None
    return fields


def _record(made: PublicKeyCredentialCreationOptions) -> Value:
    """Параметри для `navigator.credentials.create` (JSON WebAuthn Level 3): байти — base64url як `Secret`."""
    selection = made.authenticator_selection
    if selection is None or made.user.display_name is None:
        raise ValueError("passkey: generate_registration_options без authenticator_selection чи display_name")
    return {
        "rp": {"id": Host(), "name": Fixed("webauthn.rp.name")},
        "user": {
            "id": Secret(_b64(made.user.id)),
            "name": Id(_SHOWCASE, made.user.name),
            "displayName": Id(_SHOWCASE, made.user.display_name),
        },
        "challenge": Secret(_b64(made.challenge)),
        "pubKeyCredParams": tuple(
            {"type": _fixed(param.type), "alg": Num(int(param.alg), -_ALG_LIMIT, _ALG_LIMIT)}
            for param in made.pub_key_cred_params
        ),
        "timeout": Num(made.timeout or 0, 1, _TIMEOUT_HI),
        "excludeCredentials": (),
        "authenticatorSelection": {
            "residentKey": _fixed(selection.resident_key),
            "requireResidentKey": Flag(bool(selection.require_resident_key)),
            "userVerification": _fixed(selection.user_verification),
        },
        "attestation": _fixed(made.attestation),
    }


def _request(made: PublicKeyCredentialRequestOptions) -> Value:
    """Параметри для `navigator.credentials.get` (JSON WebAuthn Level 3): `allowCredentials` порожній."""
    if made.rp_id is None:
        raise ValueError("passkey: generate_authentication_options без rp_id")
    return {
        "challenge": Secret(_b64(made.challenge)),
        "timeout": Num(made.timeout or 0, 1, _TIMEOUT_HI),
        "rpId": Host(),
        "allowCredentials": (),
        "userVerification": _fixed(made.user_verification),
    }


def _fixed(value: Enum | str | None) -> Fixed:
    """Значення py_webauthn як `Fixed`; поза переліком — ValueError (наш код, не вхід)."""
    text = value.value if isinstance(value, Enum) else value
    if not isinstance(text, str) or text not in _FIXED:
        raise ValueError("passkey: значення WebAuthn не з переліку")
    return Fixed(_FIXED[text])


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise ValueError("не base64url") from None
