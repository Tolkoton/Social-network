"""Створення вітрини passkey-ем (Docs/flow.md, «Що роблять програми», кроки 4–5).

`options` (`POST /passkey/new/options`, форма з `flow`): параметри WebAuthn для телефона з
`generate_registration_options` — rp id — хост `BASE_URL`, rp name «Мережа вітрин», `user.name` і
`user.display_name` — номер вітрини a-…, виданий тут, а записаний лише після перевірки; resident key і user
verification required, ES256 і RS256, attestation none. Challenge, номер і sha256 печатки `flow` лягають у
печатку `ceremony` (`auth/flow.py: seal_payload`, 10 хвилин) — у базі до перевірки нічого немає.

`new` (`POST /passkey/new`, форма з `flow`, `ceremony`, `credential`): `verify_registration_response` з origin
`BASE_URL` і rp id — хост. Добре — в одній транзакції вітрина (active), passkey (лише відкритий ключ COSE і
`sign_count`), події `showcase.created` і `passkey.added` (лише a-), одноразовий код (у `token` — sha256, kind
code, програма, адреса, `resource`, PKCE challenge із `flow`). Погано — None: сторінка `rejection`, нічого не
створено. Та сама церемонія вдруге — той самий номер вітрини, тож запис відкидає база (`UniqueViolation`).
"""

import base64
import binascii
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from urllib.parse import parse_qsl

import psycopg
from webauthn import generate_registration_options, verify_registration_response
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialCreationOptions,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from vitryny.auth.authorize import Flow, Refusal, still_valid
from vitryny.auth.flow import seal_payload, unseal, unseal_payload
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
_CEREMONY = frozenset({"challenge", "showcase", "flow", "issued_at"})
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
    made = generate_registration_options(
        rp_id=Host().name,
        rp_name=Fixed("webauthn.rp.name").text,
        user_name=showcase,
        user_display_name=showcase,
        user_id=_unb64(ids.secret()),
        challenge=_unb64(challenge),
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            require_resident_key=True,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        supported_pub_key_algs=_ALGS,
    )
    ceremony = seal_payload({"challenge": challenge, "showcase": showcase, "flow": ids.digest(fields["flow"])})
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
    challenge, showcase = ceremony["challenge"], ceremony["showcase"]
    if not isinstance(challenge, str) or not isinstance(showcase, str):
        return None
    try:
        expected = _unb64(Secret(challenge).value)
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
    now = datetime.now(UTC)
    try:
        with db.connect() as conn, db.transaction(conn) as tx:
            tx.execute("INSERT INTO showcase (id, created_at, state) VALUES (%s, %s, %s)", (number.value, now, _STATE))
            tx.execute(
                "INSERT INTO passkey (credential_id, showcase, public_key, sign_count, created_at)"
                " VALUES (%s, %s, %s, %s, %s)",
                (_b64(verified.credential_id), number.value, verified.credential_public_key, verified.sign_count, now),
            )
            append(tx, EventType.SHOWCASE_CREATED, showcase=number)
            append(tx, EventType.PASSKEY_ADDED, showcase=number)
            tx.execute(
                "INSERT INTO token (hash, kind, showcase, client, resource, challenge, redirect_uri, created_at,"
                " last_seen, calls, revoked_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NULL, 0, NULL)",
                (
                    ids.digest(code),
                    CODE_KIND,
                    number.value,
                    flow.client_id,
                    Link("/mcp").url,
                    flow.code_challenge,
                    flow.redirect_uri.value,
                    now,
                ),
            )
    except psycopg.errors.UniqueViolation:
        return None
    return Created(flow.redirect_uri, Secret(code), flow.state, number)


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
