"""Програмний passkey оператора: справжній клієнт WebAuthn для `vn login new --until code`.

Той самий шлях, що в телефона: параметри з `POST /passkey/new/options`, відповідь у форматі JSON WebAuthn
Level 3 (`clientDataJSON`, `attestationObject`) і та сама перевірка py_webauthn на сервері. Ключ — ES256
(P-256) з `cryptography`; attestation none; authenticatorData — rpIdHash, прапорці UP, UV і AT, лічильник 0 і
attested credential data (AAGUID нулі, credential id 32 випадкові байти, відкритий ключ COSE у CBOR через
`cbor2`). Ключ лежить у `.cache/vn/ПРОФІЛЬ/passkeys/ІМ'Я.json` з правами 600 — його вхід «У мене вже є
вітрина» підпише згодом.
"""

import base64
import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

import cbor2
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

ES256 = -7
_UP, _UV, _AT = 0x01, 0x04, 0x40
_AAGUID = bytes(16)
_CREDENTIAL_ID_BYTES = 32


class PasskeyRefused(Exception):
    """Параметри сервера не годяться для цього passkey (без значень із відповіді)."""


@dataclass(frozen=True)
class Made:
    """Відповідь «телефона» (JSON для поля `credential`) і ключ, який треба зберегти, якщо сервер прийме."""

    credential: dict[str, object]
    showcase: str
    credential_id: str
    private_key: ec.EllipticCurvePrivateKey


def create(options: object, origin: str) -> Made:
    """`navigator.credentials.create` для параметрів сервера: новий ключ P-256 і відповідь з attestation none.

    `origin` — те, що «браузер» пише в clientData (справжній — BASE_URL; чужий — перевірка відмови).
    """
    if not isinstance(options, dict):
        raise PasskeyRefused("параметри — не об'єкт")
    rp, user, challenge, params = (
        options.get("rp"),
        options.get("user"),
        options.get("challenge"),
        options.get("pubKeyCredParams"),
    )
    if not isinstance(rp, dict) or not isinstance(rp.get("id"), str):
        raise PasskeyRefused("немає rp.id")
    if not isinstance(user, dict) or not isinstance(user.get("name"), str):
        raise PasskeyRefused("немає user.name")
    if not isinstance(challenge, str):
        raise PasskeyRefused("немає challenge")
    if not isinstance(params, list) or not any(isinstance(p, dict) and p.get("alg") == ES256 for p in params):
        raise PasskeyRefused("сервер не приймає ES256")
    key = ec.generate_private_key(ec.SECP256R1())
    numbers = key.public_key().public_numbers()
    cose = cbor2.dumps({1: 2, 3: ES256, -1: 1, -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")})
    credential_id = secrets.token_bytes(_CREDENTIAL_ID_BYTES)
    auth_data = (
        hashlib.sha256(rp["id"].encode("utf-8")).digest()
        + bytes([_UP | _UV | _AT])
        + (0).to_bytes(4, "big")
        + _AAGUID
        + len(credential_id).to_bytes(2, "big")
        + credential_id
        + cose
    )
    client_data = json.dumps(
        {"type": "webauthn.create", "challenge": challenge, "origin": origin, "crossOrigin": False},
        separators=(",", ":"),
    ).encode("utf-8")
    attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
    identifier = _b64(credential_id)
    credential: dict[str, object] = {
        "id": identifier,
        "rawId": identifier,
        "type": "public-key",
        "response": {
            "clientDataJSON": _b64(client_data),
            "attestationObject": _b64(attestation),
            "transports": ["internal"],
        },
        "clientExtensionResults": {},
        "authenticatorAttachment": "platform",
    }
    return Made(credential, user["name"], identifier, key)


def save(path: Path, made: Made, rp_id: str) -> None:
    """Ключ passkey у файл з правами 600 (тека — 700); файл пишеться наново."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    pem = made.private_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode("ascii")
    record = {
        "showcase": made.showcase,
        "rp_id": rp_id,
        "credential_id": made.credential_id,
        "sign_count": 0,
        "private_key": pem,
    }
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
