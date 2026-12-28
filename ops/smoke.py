"""`vn smoke [--at dev]` — увесь вхід agent від кінця до кінця на сервері профілю, по рядку на крок.

Кроки: `about` без token (200, дві версії); `initialize` без token (401 і адреса метаданих у `WWW-Authenticate`);
метадані ресурсу за тією адресою й метадані сервера входу (200); `/register` (201, k-…); вхід програмним passkey
(`ops/passkey.py`) з origin `BASE_URL` (303 з кодом, той самий `state` і `iss`); `/token` (200; `expires_in` — `v.token_days` днів
з налаштувань бази, картка 23); `me` (200, a-…);
refresh (200, нова пара); `me` новим token (200, та сама вітрина). Рядок — номер, що зроблено, код відповіді, що
очікувано і «збіг» чи «розбіжність»; самих token, кодів і ключів не друкує. Розбіжність — код 1; крок, до якого не
дійшло, — теж розбіжність.

Програма й passkey — під іменем `smoke-…` у `.cache/vn/ПРОФІЛЬ/agents/` і `.cache/vn/ПРОФІЛЬ/passkeys/` (права 600),
як у `vn login new`: `vn mcp … --as smoke-…` і `vn login existing --passkey smoke-…` їх беруть.
"""

import base64
import hashlib
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import psycopg

from ops import passkey
from vitryny.base import config
from vitryny.settings import Refused, value
from vitryny.store import db

MCP_VERSION = "2026-07-28"
REDIRECT = "http://127.0.0.1:8766/cb"
_TIMEOUT = 15
_FLOW_FIELD = re.compile(r'name="flow" value="([A-Za-z0-9_.-]+)"')
_METADATA = re.compile(r'resource_metadata="([^"]+)"')
_CODE = re.compile(r"[A-Za-z0-9_-]{43}")
_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
_SUFFIX = 8
_STEPS = 10
_DAY = 86400


@dataclass
class _Smoke:
    """Рядки кроків і чи всі збіглися."""

    client: httpx.Client
    base_url: str
    done: int = 0
    good: bool = True
    lines: list[str] = field(default_factory=list)

    def step(self, what: str, response: httpx.Response, expected: int, detail: str, ok: bool) -> bool:
        """Друкує рядок кроку; збіг — код як очікувано і `ok`."""
        self.done += 1
        same = response.status_code == expected and ok
        self.good = self.good and same
        tail = f"; {detail}" if detail else ""
        print(f"{self.done}. {what}: код {response.status_code} (очікувано {expected}){tail} — {'збіг' if same else 'розбіжність'}")
        return same

    def rpc(self, method: str, params: object, token: str | None) -> httpx.Response:
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if method != "initialize":
            headers["MCP-Protocol-Version"] = MCP_VERSION
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return self.client.post("/mcp", content=json.dumps(message).encode("utf-8"), headers=headers)


def run(root: Path, profile: str, base_url: str) -> int:
    """Усі кроки проти `base_url`; код 1 — розбіжність.

    Адреса мовчить на першому кроці — httpx.ConnectError до першого рядка виводу: на local `vn` тоді піднімає
    фоновий сервер і пробує ще раз (`_reach`).
    """
    with httpx.Client(base_url=base_url, follow_redirects=False, timeout=_TIMEOUT) as client:
        state = _Smoke(client, base_url)
        first = state.rpc("tools/call", {"name": "about", "arguments": {}}, None)
        name = "smoke-" + "".join(secrets.choice(_ALPHABET) for _ in range(_SUFFIX))
        print(f"профіль: {profile}")
        print(f"адреса: {base_url}")
        print(f"програма й passkey: {name}")
        try:
            _walk(state, root / ".cache" / "vn" / profile, name, first)
        except httpx.HTTPError as error:
            print(f"{state.done + 1}. адреса не відповіла ({type(error).__name__})")
            state.good = False
    if state.done < _STEPS:
        print(f"не дійшло: кроки {state.done + 1}–{_STEPS}")
        state.good = False
    print(f"кроків: {state.done} з {_STEPS}")
    print("усі збіглися" if state.good else "є розбіжність")
    return 0 if state.good else 1


def _walk(state: _Smoke, folder: Path, name: str, first: httpx.Response) -> None:
    """Кроки по черзі; на розбіжності, без якої далі не піти, — зупинка."""
    versions = _result(first)
    server, vocab = versions.get("server"), versions.get("vocab")
    two = isinstance(server, str) and isinstance(vocab, int)
    state.step("about без token", first, 200, f"server {server}, vocab {vocab}" if two else "версій немає", two)

    hello = state.rpc("initialize", {"protocolVersion": MCP_VERSION, "capabilities": {}}, None)
    found = _METADATA.search(hello.headers.get("www-authenticate", ""))
    address = found.group(1) if found is not None else ""
    ours = address.startswith(state.base_url + "/.well-known/oauth-protected-resource")
    state.step(
        "initialize без token",
        hello,
        401,
        f"адреса метаданих у WWW-Authenticate: {'BASE_URL' if ours else 'немає' if not address else 'чужа'}",
        ours,
    )
    if not ours:
        return

    resource = state.client.get(urlsplit(address).path)
    body = _json(resource)
    same = body.get("resource") == state.base_url + "/mcp"
    state.step("метадані ресурсу", resource, 200, f"resource: {'BASE_URL/mcp' if same else 'інший'}", same)
    server_meta = state.client.get("/.well-known/oauth-authorization-server")
    issuer = _json(server_meta).get("issuer") == state.base_url
    state.step("метадані сервера входу", server_meta, 200, f"issuer: {'BASE_URL' if issuer else 'інший'}", issuer)

    registration = {
        "client_name": name,
        "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    registered = state.client.post("/register", json=registration)
    client_id = _json(registered).get("client_id")
    program = isinstance(client_id, str) and client_id.startswith("k-")
    state.step("/register", registered, 201, f"програма {client_id}" if program else "client_id немає", program)
    if not isinstance(client_id, str) or not program:
        return
    _save(folder / "agents" / f"{name}.json", {"client_id": client_id, "redirect_uri": REDIRECT})

    entered = _enter(state, folder, name, client_id)
    if entered is None:
        return
    code, verifier, showcase = entered
    resource_url = state.base_url + "/mcp"
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": client_id,
        "code_verifier": verifier,
        "resource": resource_url,
    }
    issued = state.client.post("/token", data=form)
    pair = _pair(issued)
    days, given = _token_days(), _json(issued).get("expires_in")
    lasts = days is not None and given == days * _DAY
    shown = f"expires_in {given // _DAY if isinstance(given, int) else '—'} днів, v.token_days {days or '—'}"
    detail = f"{'пара token' if pair else 'token немає'}; {shown}"
    if not state.step("/token", issued, 200, detail, pair is not None and lasts):
        return
    assert pair is not None
    agent = {"client_id": client_id, "redirect_uri": REDIRECT, "showcase": showcase}
    _save(folder / "agents" / f"{name}.json", {**agent, "token": pair[0], "refresh_token": pair[1]})

    _me(state, "me", pair[0], showcase)
    again = {"grant_type": "refresh_token", "refresh_token": pair[1], "client_id": client_id, "resource": resource_url}
    renewed = state.client.post("/token", data=again)
    fresh = _pair(renewed)
    new = fresh is not None and fresh[0] != pair[0] and fresh[1] != pair[1]
    if not state.step("refresh", renewed, 200, "нова пара" if new else "нової пари немає", new):
        return
    assert fresh is not None
    _save(
        folder / "agents" / f"{name}.json",
        {**agent, "token": fresh[0], "refresh_token": fresh[1], "old_refresh_token": pair[1]},
    )
    _me(state, "me новим token", fresh[0], showcase)


def _enter(state: _Smoke, folder: Path, name: str, client_id: str) -> tuple[str, str, str] | None:
    """`/authorize`, options, програмний passkey з origin BASE_URL і `/passkey/new`: (код, verifier, a-…) чи None."""
    verifier = secrets.token_urlsafe(32)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    auth_state = secrets.token_urlsafe(16)
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "resource": state.base_url + "/mcp",
        "state": auth_state,
    }
    what = "вхід програмним passkey (origin BASE_URL)"
    page = state.client.get("/authorize", params=params)
    found = _FLOW_FIELD.search(page.text) if page.status_code == 200 else None
    if found is None:
        state.step(what, page, 303, f"сторінка входу: код {page.status_code}, поля flow немає", False)
        return None
    flow = found.group(1)
    options = state.client.post("/passkey/new/options", data={"flow": flow})
    given = _json(options)
    if options.status_code != 200 or not isinstance(given.get("ceremony"), str):
        state.step(what, options, 303, "параметрів passkey немає", False)
        return None
    try:
        made = passkey.create(given.get("options"), state.base_url)
    except passkey.PasskeyRefused as refused:
        state.step(what, options, 303, f"passkey не створено: {refused}", False)
        return None
    form = {"flow": flow, "ceremony": given["ceremony"], "credential": json.dumps(made.credential)}
    created = state.client.post("/passkey/new", data=form)
    base, _, query = created.headers.get("location", "").partition("?")
    fields = parse_qs(query, keep_blank_values=True)
    codes = fields.get("code", [])
    got = len(codes) == 1 and _CODE.fullmatch(codes[0]) is not None
    checks = [
        f"код {'отримано' if got else 'немає'}",
        f"адреса програми {'та сама' if base == REDIRECT else 'інша'}",
        f"state {'збігся' if fields.get('state') == [auth_state] else 'ні'}",
        f"iss {'збігся' if fields.get('iss') == [state.base_url] else 'ні'}",
        f"вітрина {made.showcase}",
    ]
    ok = got and base == REDIRECT and fields.get("state") == [auth_state] and fields.get("iss") == [state.base_url]
    if not state.step(what, created, 303, ", ".join(checks), ok):
        return None
    record = given.get("options")
    rp = record.get("rp") if isinstance(record, dict) else None
    rp_id = rp.get("id") if isinstance(rp, dict) else None
    if isinstance(rp_id, str):
        passkey.save(folder / "passkeys" / f"{name}.json", made, rp_id)
    return codes[0], verifier, made.showcase


def _me(state: _Smoke, what: str, token: str, showcase: str) -> None:
    answer = state.rpc("tools/call", {"name": "me", "arguments": {}}, token)
    shown = _result(answer).get("showcase")
    same = shown == showcase
    detail = f"вітрина {shown}" + ("" if same else f", очікувано {showcase}") if isinstance(shown, str) else "вітрини немає"
    state.step(what, answer, 200, detail, same)


def _json(response: httpx.Response) -> dict[str, object]:
    """Тіло JSON-об'єкт; інше — порожньо."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _result(response: httpx.Response) -> dict[str, object]:
    """`result.structuredContent` відповіді `tools/call`; немає — порожньо."""
    result = _json(response).get("result")
    content = result.get("structuredContent") if isinstance(result, dict) else None
    return content if isinstance(content, dict) else {}


def _token_days() -> int | None:
    """Чинне `v.token_days` зі спільної бази (`settings.value`); бази чи важеля немає — None."""
    try:
        with db.connect() as conn:
            return value(conn, "v.token_days")
    except (config.ConfigRefused, db.DatabaseUnreachable, Refused, psycopg.Error):
        return None


def _pair(response: httpx.Response) -> tuple[str, str] | None:
    """(access, refresh) з відповіді `/token` 200; інакше None."""
    if response.status_code != 200:
        return None
    body = _json(response)
    access, refresh = body.get("access_token"), body.get("refresh_token")
    if not isinstance(access, str) or not isinstance(refresh, str) or access == refresh:
        return None
    return access, refresh


def _save(path: Path, data: dict[str, object]) -> None:
    """Файл програми наново, з правами 600 (у ньому token), як у `vn login new`."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(json.dumps(data) + "\n")
