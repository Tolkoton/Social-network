"""`GET /authorize`, RFC 6749 розділ 4.1.1, з PKCE (RFC 7636) і `resource` (RFC 8707): чи можна показати людині сторінку входу.

Спершу програма й адреса: невідомий чи неактивний `client_id`, адреса не точно з реєстрації (чи її немає) або
поле двічі — `Refusal` без `redirect`, сторінка з кодом і без переходу (RFC 6749, розділ 4.1.2.1: на непевну
адресу не переходять). Далі решта: `response_type` лише `code`, `code_challenge_method` лише `S256`,
`code_challenge` — 43 знаки base64url, `resource` (може не бути — старіша програма; token однаково прив'язано
до BASE_URL + `/mcp`) лише ця адреса, `state` — 1–512 знаків VSCHAR; кожне поле — не більше разу. Відмова
тут — `Refusal` з `redirect` і `state`: 302 з `error` без опису. Інші поля (`scope` тощо) пропускає мовчки.

Нічого не пише ні в базу, ні в журнал: людина закрила сторінку — можна почати знову.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from vitryny.base import ids
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, EchoForm, EchoRefused, Link
from vitryny.store import db

_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
_ACTIVE = "active"
_OURS = ("client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method", "resource", "state")


@dataclass(frozen=True)
class Flow:
    """Добрий запит authorize. `client_name` — чужий текст лише для сторінки людини: у печатку `flow` не йде."""

    client_id: str
    redirect_uri: Echo
    code_challenge: str
    state: Echo | None
    client_name: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Refusal:
    """Відмова: код OAuth (`Fixed`); з `redirect` — 302 на адресу програми з `error` і `state`, без — сторінка з кодом."""

    error: Fixed
    redirect: Echo | None = None
    state: Echo | None = None


def check(params: Sequence[tuple[str, str]]) -> Flow | Refusal:
    """Поля рядка запиту (усі, з повторами) → `Flow` чи `Refusal`. Читає лише `client`."""
    values: dict[str, list[str]] = {name: [] for name in _OURS}
    for key, value in params:
        if key in values:
            values[key].append(value)
    client_ids, redirects = values["client_id"], values["redirect_uri"]
    if len(client_ids) != 1:
        return Refusal(Fixed("oauth.error.invalid_client"))
    client = _client(client_ids[0])
    if client is None:
        return Refusal(Fixed("oauth.error.invalid_client"))
    name, registered = client
    if len(redirects) != 1 or redirects[0] not in registered:
        return Refusal(Fixed("oauth.error.invalid_request"))
    redirect = Echo(redirects[0], EchoForm.REDIRECT_URI)
    states = values["state"]
    state = _state(states[0]) if len(states) == 1 else None

    def refused(key: str) -> Refusal:
        return Refusal(Fixed(key), redirect, state)

    if len(states) > 1 or (states and state is None):
        return refused("oauth.error.invalid_request")
    response_types = values["response_type"]
    if len(response_types) != 1:
        return refused("oauth.error.invalid_request")
    if response_types[0] != Fixed("oauth.response_type.code").text:
        return refused("oauth.error.unsupported_response_type")
    methods, challenges = values["code_challenge_method"], values["code_challenge"]
    if methods != [Fixed("oauth.pkce.s256").text]:
        return refused("oauth.error.invalid_request")
    if len(challenges) != 1 or _CHALLENGE.fullmatch(challenges[0]) is None:
        return refused("oauth.error.invalid_request")
    resources = values["resource"]
    if len(resources) > 1:
        return refused("oauth.error.invalid_request")
    if resources and resources[0] != Link("/mcp").url:
        return refused("oauth.error.invalid_target")
    return Flow(client_ids[0], redirect, challenges[0], state, name)


def still_valid(flow: Flow) -> bool:
    """Програма з печатки `flow` ще активна, і її адреса ще з реєстрації (наступні кроки після сторінки входу)."""
    client = _client(flow.client_id)
    return client is not None and flow.redirect_uri.value in client[1]


def _client(client_id: str) -> tuple[str | None, list[str]] | None:
    """Назва й адреси активної програми `k-`; не номер, немає чи не активна — None."""
    try:
        ids.parse("k", client_id)
    except ValueError:
        return None
    with db.connect() as conn:
        row = conn.execute("SELECT name, redirect_uris, state FROM client WHERE id = %s", (client_id,)).fetchone()
    if row is None or row[2] != _ACTIVE:
        return None
    name, uris = row[0], row[1]
    listed = uris if isinstance(uris, list) else []
    return (name if isinstance(name, str) else None), [uri for uri in listed if isinstance(uri, str)]


def _state(value: str) -> Echo | None:
    """`state` як `Echo`; не VSCHAR чи довший за 512 — None."""
    try:
        return Echo(value, EchoForm.STATE)
    except EchoRefused:
        return None
