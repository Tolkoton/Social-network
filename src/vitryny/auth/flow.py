"""Печатка запиту authorize для прихованого поля `flow` сторінки входу.

`seal`: JSON із полями `Flow` (без назви програми) і часом видачі, base64url, крапка, HMAC-SHA256 ключем
`SIGNING_KEY` (base64url). `unseal`: підпис не той, вигляд не той чи минуло 10 хвилин — `Refusal`
`invalid_request` без переходу. Назву програми й те, чи вона ще активна, наступний крок бере з `client` знову.

`seal_payload` і `unseal_payload` — та сама печатка для інших полів (церемонія passkey, `auth/passkey.py`):
різні набори ключів не переплутати — `unseal_payload` вимагає точно свій набір; строк — свій (`lifetime`).
"""

import base64
import binascii
import hashlib
import hmac
import json
import time

from vitryny.auth.authorize import Flow
from vitryny.auth.refusal import Refusal
from vitryny.base import config
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, EchoForm, EchoRefused, Sealed

LIFETIME = 600  # секунд: скільки діє сторінка входу
_SKEW = 60  # секунд: час видачі трохи попереду — годинники екземплярів Cloud Run
_KEYS = frozenset({"client_id", "redirect_uri", "code_challenge", "state", "issued_at"})


def seal(flow: Flow) -> str:
    """Підписаний рядок з полями `flow` і часом видачі; знаки лише base64url і крапка."""
    payload: dict[str, object] = {
        "client_id": flow.client_id,
        "redirect_uri": flow.redirect_uri.value,
        "code_challenge": flow.code_challenge,
        "state": None if flow.state is None else flow.state.value,
    }
    return seal_payload(payload).value


def unseal(s: str) -> Flow | Refusal:
    """`Flow` з печатки, якщо підпис ключа `SIGNING_KEY` збігся й минуло не більше 10 хвилин; інакше `Refusal`."""
    refused = Refusal(Fixed("oauth.error.invalid_request"))
    payload = unseal_payload(s, _KEYS)
    if payload is None:
        return refused
    client_id, redirect, challenge, state = (
        payload["client_id"],
        payload["redirect_uri"],
        payload["code_challenge"],
        payload["state"],
    )
    if not isinstance(client_id, str) or not isinstance(challenge, str) or not isinstance(redirect, str):
        return refused
    if state is not None and not isinstance(state, str):
        return refused
    try:
        return Flow(
            client_id,
            Echo(redirect, EchoForm.REDIRECT_URI),
            challenge,
            None if state is None else Echo(state, EchoForm.STATE),
        )
    except EchoRefused:
        return refused


def seal_payload(payload: dict[str, object]) -> Sealed:
    """Печатка полів `payload` (JSON) з часом видачі `issued_at`: base64url тіла, крапка, base64url HMAC-SHA256."""
    body = _b64(json.dumps({**payload, "issued_at": int(time.time())}, separators=(",", ":"), sort_keys=True).encode())
    return Sealed(body + "." + _b64(_sign(body)))


def unseal_payload(s: str, keys: frozenset[str], lifetime: int = LIFETIME) -> dict[str, object] | None:
    """Поля печатки (з `issued_at`), якщо підпис збігся, ключі — точно `keys` і минуло не більше `lifetime` секунд
    (типово 10 хвилин); інакше None."""
    body, dot, signature = s.partition(".")
    if not dot:
        return None
    try:
        if not hmac.compare_digest(_unb64(signature), _sign(body)):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, binascii.Error):
        return None
    if not isinstance(payload, dict) or set(payload) != keys:
        return None
    issued = payload["issued_at"]
    if isinstance(issued, bool) or not isinstance(issued, int):
        return None
    if not -_SKEW <= int(time.time()) - issued <= lifetime:
        return None
    return payload


def _sign(body: str) -> bytes:
    return hmac.new(config.secret("SIGNING_KEY").encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    """base64url без `=`; інші знаки — ValueError."""
    if not text.isascii():
        raise ValueError("не base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
