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

from vitryny.auth.authorize import Flow, still_valid
from vitryny.auth.flow import seal_payload, unseal, unseal_payload
from vitryny.auth.refusal import Refusal
from vitryny.base import ids
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Flag, Host, Id, Link, Num, Secret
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


def options(body: bytes) -> Value | None:
    """Параметри створення passkey і печатка `ceremony`; печатка `flow` не годиться чи програми вже немає — None."""
    fields = _form(body, ("flow",))
    if fields is None:
        return None
    flow = _flow(fields["flow"])
    if flow is None:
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
        {"challenge": challenge, "showcase": showcase, "user": user, "flow": ids.digest(fields["flow"])}
    )
    return {"options": _record(made), "ceremony": ceremony}


def new(body: bytes) -> Created | None:
    """Перевіряє відповідь телефона й створює вітрину, passkey, події й код в одній транзакції; погано — None."""
    fields = _form(body, ("flow", "ceremony", "credential"))
    if fields is None:
        return None
    flow = _flow(fields["flow"])
    ceremony = unseal_payload(fields["ceremony"], _CEREMONY)
    if flow is None or ceremony is None or ceremony["flow"] != ids.digest(fields["flow"]):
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
    code = ids.secret()
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            # Час — уже в транзакції: created_at вітрини й `at` її події розходяться менш ніж на секунду (replay).
            now = datetime.now(UTC)
            tx.execute(
                "INSERT INTO showcase (id, created_at, state, user_handle) VALUES (%s, %s, %s, %s)",
                (number.value, now, _STATE, handle),
            )
            tx.execute(
                "INSERT INTO passkey (credential_id, showcase, public_key, sign_count, created_at, backed_up)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    _b64(verified.credential_id),
                    number.value,
                    verified.credential_public_key,
                    verified.sign_count,
                    now,
                    verified.credential_backed_up,
                ),
            )
            append(tx, EventType.SHOWCASE_CREATED, showcase=number)
            append(tx, EventType.PASSKEY_ADDED, showcase=number)
            _code(tx, code, number, flow, now)
    except psycopg.errors.UniqueViolation:
        return None
    return Created(flow.redirect_uri, Secret(code), flow.state, number)


def existing_options(body: bytes) -> Value | None:
    """Параметри входу passkey-ем і печатка `ceremony`; печатка `flow` не годиться чи програми вже немає — None."""
    fields = _form(body, ("flow",))
    if fields is None or _flow(fields["flow"]) is None:
        return None
    challenge = ids.secret()
    made = generate_authentication_options(
        rp_id=Host().name,
        challenge=_unb64(challenge),
        allow_credentials=[],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    ceremony = seal_payload({"challenge": challenge, "flow": ids.digest(fields["flow"])})
    return {"options": _request(made), "ceremony": ceremony}


def known(body: bytes) -> Value | None:
    """`{"known": так|ні}` — чи є рядок passkey з цим `credential_id`; печатка `flow` чи форма не годиться — None."""
    fields = _form(body, ("flow", "credential"))
    if fields is None or _CREDENTIAL_ID.fullmatch(fields["credential"]) is None or _flow(fields["flow"]) is None:
        return None
    with db.connect() as conn:
        row = conn.execute("SELECT 1 FROM passkey WHERE credential_id = %s", (fields["credential"],)).fetchone()
    return {"known": Flag(row is not None)}


def existing(body: bytes) -> Created | Missing | Inactive | None:
    """Перевіряє підпис passkey вітрини, пише `sign_count`, `backed_up` і код; рядка немає — `Missing`, вітрина не
    active — `Inactive`, погано — None."""
    fields = _form(body, ("flow", "ceremony", "credential"))
    if fields is None:
        return None
    flow = _flow(fields["flow"])
    ceremony = unseal_payload(fields["ceremony"], _EXISTING)
    if flow is None or ceremony is None or ceremony["flow"] != ids.digest(fields["flow"]):
        return None
    challenge = ceremony["challenge"]
    if not isinstance(challenge, str):
        return None
    try:
        expected = _unb64(Secret(challenge).value)
        credential = parse_authentication_credential_json(fields["credential"])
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
    showcase, public_key, count, showcase_state = row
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
        number = Id(_SHOWCASE, str(showcase))
    except (WebAuthnException, ValueError):
        return None
    code = ids.secret()
    now = datetime.now(UTC)
    with db.connect() as conn, db.transaction(conn) as tx:
        moved = tx.execute(
            "UPDATE passkey SET sign_count = %s, backed_up = %s WHERE credential_id = %s AND sign_count = %s",
            (verified.new_sign_count, verified.credential_backed_up, credential_id, count),
        ).rowcount
        if moved != 1:
            raise psycopg.Rollback()
        _code(tx, code, number, flow, now)
    if moved != 1:
        return None
    return Created(flow.redirect_uri, Secret(code), flow.state, number)


def _code(tx: psycopg.Connection[tuple[object, ...]], code: str, showcase: Id, flow: Flow, now: datetime) -> None:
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


def _flow(sealed: str) -> Flow | None:
    """`Flow` з печатки, якщо програма ще активна й адреса ще з реєстрації; інакше None."""
    flow = unseal(sealed)
    if isinstance(flow, Refusal) or not still_valid(flow):
        return None
    return flow


def _form(body: bytes, names: tuple[str, ...]) -> dict[str, str] | None:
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
