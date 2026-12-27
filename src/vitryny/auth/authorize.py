"""`GET /authorize`, RFC 6749 розділ 4.1.1, з PKCE (RFC 7636) і `resource` (RFC 8707): чи можна показати людині сторінку входу.

Спершу програма й адреса: `client_id` — номер k-… програми DCR або адреса документа CIMD (`auth/cimd.py`:
документ читається й програма записується тут). Невідомий чи неактивний `client_id`, неправильний чи недоступний
документ — `invalid_client`; адреса не з реєстрації чи документа (`register.same_redirect`: точно, а на 127.0.0.1
і localhost — з будь-яким портом, RFC 8252, 7.3), її немає чи поле двічі — `invalid_request`. Далі решта:
`response_type` лише `code` (інакше `unsupported_response_type`), `code_challenge_method` лише `S256`,
`code_challenge` — 43 знаки base64url, `resource` (може не бути — старіша програма; token однаково прив'язано
до BASE_URL + `/mcp`) лише ця адреса (інакше `invalid_target`), `state` — 1–512 знаків VSCHAR; кожне поле — не
більше разу. Будь-яка відмова — `Refusal` з кодом, сторінка 400 без переходу на адресу програми (RFC 9700,
4.11.2: до входу людини наш домен нікуди не відсилає). Інші поля (`scope` тощо) пропускає мовчки.

У базу й журнал пише лише CIMD (програма з документа); інакше нічого: людина закрила сторінку — можна почати знову.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from vitryny.auth import cimd
from vitryny.auth.refusal import Refusal
from vitryny.auth.register import same_redirect
from vitryny.base import ids
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, EchoForm, EchoRefused, Link
from vitryny.store import db

_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
_ACTIVE = "active"
_OURS = ("client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method", "resource", "state")


@dataclass(frozen=True)
class Flow:
    """Добрий запит authorize. `client_id` — завжди номер k-… (і для CIMD). `client_name` — чужий текст лише для
    сторінки людини; `client_host` — хост адреси документа CIMD (для DCR — None: сторінка бере хост адреси
    повернення). Обидва в печатку `flow` не йдуть."""

    client_id: str
    redirect_uri: Echo
    code_challenge: str
    state: Echo | None
    client_name: str | None = field(default=None, compare=False)
    client_host: str | None = field(default=None, compare=False)


def check(params: Sequence[tuple[str, str]]) -> Flow | Refusal:
    """Поля рядка запиту (усі, з повторами) → `Flow` чи `Refusal`. Читає `client`; CIMD — ще документ і запис у `client`."""
    values: dict[str, list[str]] = {name: [] for name in _OURS}
    for key, value in params:
        if key in values:
            values[key].append(value)
    client_ids, redirects = values["client_id"], values["redirect_uri"]
    if len(client_ids) != 1:
        return Refusal(Fixed("oauth.error.invalid_client"))
    host: str | None = None
    number = _number(client_ids[0])
    if number is None:
        # Адреса документа CIMD: без однієї адреси повернення документ і не читаємо.
        if len(redirects) != 1:
            return Refusal(Fixed("oauth.error.invalid_request"))
        found = cimd.resolve(client_ids[0], redirects[0])
        if isinstance(found, Refusal):
            return found
        number, name, host = found.id, found.name, cimd.host(client_ids[0])
    else:
        client = _client(number, dcr_only=True)
        if client is None:
            return Refusal(Fixed("oauth.error.invalid_client"))
        name, registered = client
        if len(redirects) != 1 or not any(same_redirect(uri, redirects[0]) for uri in registered):
            return Refusal(Fixed("oauth.error.invalid_request"))
    refused = Refusal(Fixed("oauth.error.invalid_request"))
    try:
        redirect = Echo(redirects[0], EchoForm.REDIRECT_URI)
    except EchoRefused:
        return refused
    states = values["state"]
    state = _state(states[0]) if len(states) == 1 else None
    if len(states) > 1 or (states and state is None):
        return refused
    response_types = values["response_type"]
    if len(response_types) != 1:
        return refused
    if response_types[0] != Fixed("oauth.response_type.code").text:
        return Refusal(Fixed("oauth.error.unsupported_response_type"))
    methods, challenges = values["code_challenge_method"], values["code_challenge"]
    if methods != [Fixed("oauth.pkce.s256").text]:
        return refused
    if len(challenges) != 1 or _CHALLENGE.fullmatch(challenges[0]) is None:
        return refused
    resources = values["resource"]
    if len(resources) > 1:
        return refused
    if resources and resources[0] != Link("/mcp").url:
        return Refusal(Fixed("oauth.error.invalid_target"))
    return Flow(number, redirect, challenges[0], state, name, host)


def still_valid(flow: Flow) -> bool:
    """Програма з печатки `flow` ще активна, і її адреса ще з реєстрації чи документа (кроки після сторінки входу)."""
    client = _client(flow.client_id, dcr_only=False)
    return client is not None and any(same_redirect(uri, str(flow.redirect_uri.value)) for uri in client[1])


def _number(client_id: str) -> str | None:
    """Сам `client_id`, якщо це номер k-…; інакше None."""
    try:
        return ids.parse("k", client_id)
    except ValueError:
        return None


def _client(client_id: str, dcr_only: bool) -> tuple[str | None, list[str]] | None:
    """Назва й адреси активної програми `k-`; не номер, немає чи не активна — None.

    `dcr_only` — лише програма DCR: номер k-… програми CIMD у запиті authorize не годиться (вона — адреса документа).
    """
    if _number(client_id) is None:
        return None
    with db.connect() as conn:
        row = conn.execute(
            "SELECT name, redirect_uris, state, cimd_url FROM client WHERE id = %s", (client_id,)
        ).fetchone()
    if row is None or row[2] != _ACTIVE or (dcr_only and row[3] is not None):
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
