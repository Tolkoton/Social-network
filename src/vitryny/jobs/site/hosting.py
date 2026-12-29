"""Firebase Hosting REST v1beta1 (картка 65): єдине місце, де будівник говорить з Hosting.

Клієнт — `httpx` з обліковими даними `base/google.py: credentials()` (на Cloud Run — service account
`vitryny-pub`, у `vn` — `vitryny-ops`). Прочитано 2026-12-27: https://firebase.google.com/docs/reference/hosting/rest.

- `live(site)` — версія, що зараз у випуску (`sites/SITE/channels/live` → `release.version.name`); випуску ще
  немає — None.
- `clone(site, source)` — `versions:clone` з `finalize: false`: нова версія з файлами й config живої; Operation
  чекаємо до `done`.
- `create(site, config)` — нова порожня версія з config (повна збірка).
- `populate(version, files)` — `populateFiles` по 1000 шляхів (межа Google); hash `""` прибирає шлях з версії;
  відповідь — hash, які треба вивантажити, і адреса вивантаження.
- `upload(url, hash, data)` — лише `uploadRequiredHashes`; тіло — gzip файла.
- `finalize(version)`, `release(site, version)`.

`digest(body)` — sha256 `gzip.compress(body, mtime=0)` (Hosting рахує hash від gzip файла; `mtime=0` — ті самі байти,
той самий hash). `config(indexed)` — config версії (пункт 7 картки): `cleanUrls`, `trailingSlashBehavior: REMOVE`,
заголовки на `**`; без `SITE_INDEX` — ще `X-Robots-Tag: noindex`. Переходів (rewrites) немає: прибраний файл — 404.

Збій — `HostingFailed` з кодом HTTP (чи класом помилки), без тіла відповіді.
"""

import gzip
import hashlib
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx
from google.auth import exceptions as auth_exceptions
from google.auth.credentials import Credentials
from google.auth.transport.requests import Request

from vitryny.base import config as base_config
from vitryny.base import google as base_google

API = "https://firebasehosting.googleapis.com/v1beta1"
TIMEOUT = 60.0
POPULATE_BATCH = 1000  # populateFiles: «up to 1000 files» за раз (Firebase Hosting REST)
POLL_SECONDS = 1.0
UPLOAD_TYPE = "application/octet-stream"
# Заголовки сайту на `**` (картка 65, пункт 7). Cache-Control — стартове число картки. `script-src 'self'` — лише
# `/copy.js` (кнопки «Copy» на `/join`, картка 77); нова CSP доходить до Hosting лише з повною збіркою (`create`).
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none';"
        " frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cache-Control": "public, max-age=300",
}
NOINDEX = {"X-Robots-Tag": "noindex"}


class HostingFailed(Exception):
    """Firebase Hosting не відповів чи відмовив; `code` — код HTTP (None — не дійшло)."""

    def __init__(self, reason: str, code: int | None = None) -> None:
        super().__init__(reason)
        self.code = code


def digest(body: bytes) -> str:
    """hash файла для Hosting: sha256 його gzip (`mtime=0`), шістнадцятково."""
    return hashlib.sha256(packed(body)).hexdigest()


def packed(body: bytes) -> bytes:
    """gzip файла, як його вивантажує `upload`: ті самі байти — той самий gzip."""
    return gzip.compress(body, mtime=0)


def config(indexed: bool) -> dict[str, object]:
    """Config версії: чисті адреси без `.html`, без слеша в кінці, заголовки на `**`."""
    headers = dict(HEADERS) if indexed else {**HEADERS, **NOINDEX}
    return {"cleanUrls": True, "trailingSlashBehavior": "REMOVE", "headers": [{"glob": "**", "headers": headers}]}


class _Client:
    """httpx.Client і облікові дані процесу; token оновлюється, коли він не дійсний."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._credentials: Credentials = base_google.credentials(base_config.load())
        self._http = httpx.Client(timeout=TIMEOUT)

    def _token(self) -> str:
        with self._lock:
            if not self._credentials.valid:
                try:
                    # refresh у google-auth без анотацій; тип — той, що має насправді.
                    refresh: Callable[[Request], None] = self._credentials.refresh
                    refresh(Request())
                except (auth_exceptions.GoogleAuthError, OSError) as error:
                    raise HostingFailed(type(error).__name__) from None
            token = self._credentials.token
        if not isinstance(token, str) or not token:
            raise HostingFailed("облікові дані без token")
        return token

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        body: Mapping[str, object] | None = None,
        content: bytes | None = None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._token()}"}
        if content is not None:
            headers["Content-Type"] = UPLOAD_TYPE
        try:
            return self._http.request(method, url, params=params, json=body, content=content, headers=headers)
        except httpx.HTTPError as error:
            raise HostingFailed(type(error).__name__) from None


_client_lock = threading.Lock()
_client_instance: _Client | None = None


def _client() -> _Client:
    """Один клієнт на процес."""
    global _client_instance
    with _client_lock:
        if _client_instance is None:
            _client_instance = _Client()
        return _client_instance


def _json(response: httpx.Response, *codes: int) -> dict[str, object]:
    """Тіло JSON відповіді з одним із `codes`; інакше — HostingFailed з кодом HTTP."""
    if response.status_code not in codes:
        raise HostingFailed(f"HTTP {response.status_code}", response.status_code)
    try:
        value = response.json() if response.content else {}
    except ValueError:
        raise HostingFailed("відповідь не JSON", response.status_code) from None
    if not isinstance(value, dict):
        raise HostingFailed("відповідь не об'єкт JSON", response.status_code)
    return value


def _name(value: object, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise HostingFailed(f"у відповіді немає {what}")
    return value


def _site(site: str) -> str:
    return f"{API}/sites/{quote(site, safe='')}"


def live(site: str) -> str | None:
    """Назва версії в живому випуску (`sites/…/versions/…`) або None, коли випуску ще немає."""
    channel = _json(_client().send("GET", f"{_site(site)}/channels/live"), 200)
    release = channel.get("release")
    if not isinstance(release, dict):
        return None
    version = release.get("version")
    return _name(version.get("name"), "version.name") if isinstance(version, dict) else None


def clone(site: str, source: str) -> str:
    """Нова версія з файлами й config `source`, не фіналізована; чекає Operation до `done`."""
    operation = _json(
        _client().send("POST", f"{_site(site)}/versions:clone", body={"sourceVersion": source, "finalize": False}),
        200,
    )
    while operation.get("done") is not True:
        time.sleep(POLL_SECONDS)
        operation = _json(_client().send("GET", f"{API}/{_name(operation.get('name'), 'operation.name')}"), 200)
    if "error" in operation:
        raise HostingFailed("clone: Operation з помилкою")
    response = operation.get("response")
    return _name(response.get("name") if isinstance(response, dict) else None, "response.name")


def create(site: str, version_config: Mapping[str, object]) -> str:
    """Нова порожня версія з `version_config`; назва `sites/…/versions/…`."""
    version = _json(_client().send("POST", f"{_site(site)}/versions", body={"config": version_config}), 200)
    return _name(version.get("name"), "name")


@dataclass
class Populated:
    """Що повернув `populateFiles`: hash, яких у Hosting ще немає, і адреса, куди їх вивантажити."""

    required: set[str] = field(default_factory=set)
    upload_url: str = ""


def populate(version: str, files: Mapping[str, str]) -> Populated:
    """Шляхи версії → hash (`""` прибирає шлях), по `POPULATE_BATCH` за раз."""
    found = Populated()
    paths = sorted(files)
    for start in range(0, len(paths), POPULATE_BATCH):
        batch = {path: files[path] for path in paths[start : start + POPULATE_BATCH]}
        answer = _json(_client().send("POST", f"{API}/{version}:populateFiles", body={"files": batch}), 200)
        required = answer.get("uploadRequiredHashes", [])
        if not isinstance(required, list) or not all(isinstance(item, str) for item in required):
            raise HostingFailed("uploadRequiredHashes не перелік рядків")
        found.required.update(str(item) for item in required)
        url = answer.get("uploadUrl")
        if isinstance(url, str) and url:
            found.upload_url = url
    if found.required and not found.upload_url:
        raise HostingFailed("немає uploadUrl")
    return found


def upload(url: str, file_hash: str, data: bytes) -> None:
    """Вивантажити gzip файла під його hash."""
    _json(_client().send("POST", f"{url}/{file_hash}", content=data), 200)


def finalize(version: str) -> None:
    """Версія — FINALIZED: файлів більше не прийме, її можна випустити."""
    _json(
        _client().send("PATCH", f"{API}/{version}", params={"updateMask": "status"}, body={"status": "FINALIZED"}),
        200,
    )


def release(site: str, version: str) -> None:
    """Випуск версії на живий канал сайту."""
    _json(_client().send("POST", f"{_site(site)}/releases", params={"versionName": version}), 200)
