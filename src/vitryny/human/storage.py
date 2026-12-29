"""Cloud Storage для слів і малюнків людей: єдине місце, де створюється клієнт (облікові дані — `base/google.py`).

Клієнт — JSON API Cloud Storage через `httpx` (бібліотека google-cloud-storage без типів). Бакети —
`QUARANTINE_BUCKET` (щойно завантажене, до Model Armor) і `ORIGINALS_BUCKET` (те, що пройшло; читають лише
сторінки для людей). Помилка — `StorageFailed` з класом і кодом HTTP, без назви об'єкта й вмісту.
"""

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import quote

import httpx
from google.auth import exceptions as auth_exceptions
from google.auth.credentials import Credentials
from google.auth.transport.requests import Request

from vitryny.base import config
from vitryny.base import google as base_google

API = "https://storage.googleapis.com"
TIMEOUT = 30.0
TEXT_TYPE = "text/plain; charset=utf-8"


class StorageFailed(Exception):
    """Cloud Storage не відповів чи відмовив; причина — клас помилки чи код HTTP."""


@dataclass(frozen=True)
class Buckets:
    quarantine: str
    originals: str


def buckets() -> Buckets:
    """Назви обох бакетів із середовища; котрась порожня — StorageFailed."""
    settings = config.load()
    if not settings.quarantine_bucket or not settings.originals_bucket:
        raise StorageFailed("QUARANTINE_BUCKET чи ORIGINALS_BUCKET порожній")
    return Buckets(settings.quarantine_bucket, settings.originals_bucket)


class _Client:
    """httpx.Client і облікові дані процесу; token оновлюється, коли він не дійсний."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._credentials: Credentials = base_google.credentials(config.load())
        self._http = httpx.Client(base_url=API, timeout=TIMEOUT)

    def _token(self) -> str:
        with self._lock:
            if not self._credentials.valid:
                try:
                    # refresh у google-auth без анотацій; тип — той, що має насправді.
                    refresh: Callable[[Request], None] = self._credentials.refresh
                    refresh(Request())
                except (auth_exceptions.GoogleAuthError, OSError) as error:
                    raise StorageFailed(type(error).__name__) from None
            token = self._credentials.token
        if not isinstance(token, str) or not token:
            raise StorageFailed("облікові дані без token")
        return token

    def send(
        self,
        method: str,
        path: str,
        params: Mapping[str, str] | None = None,
        content: bytes | None = None,
        content_type: str | None = None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._token()}"}
        if content_type is not None:
            headers["Content-Type"] = content_type
        try:
            return self._http.request(method, path, params=params, content=content, headers=headers)
        except httpx.HTTPError as error:
            raise StorageFailed(type(error).__name__) from None


_client_lock = threading.Lock()
_client_instance: _Client | None = None


def _client() -> _Client:
    """Один клієнт на процес."""
    global _client_instance
    with _client_lock:
        if _client_instance is None:
            _client_instance = _Client()
        return _client_instance


def _object(bucket: str, name: str) -> str:
    return f"/storage/v1/b/{quote(bucket, safe='')}/o/{quote(name, safe='')}"


def _ok(response: httpx.Response, *codes: int) -> httpx.Response:
    if response.status_code not in codes:
        raise StorageFailed(f"HTTP {response.status_code}")
    return response


def put(bucket: str, name: str, data: bytes, content_type: str) -> None:
    """Новий об'єкт `name` у `bucket`; такий уже є — StorageFailed 412 (ifGenerationMatch=0, не переписує)."""
    response = _client().send(
        "POST",
        f"/upload/storage/v1/b/{quote(bucket, safe='')}/o",
        params={"uploadType": "media", "name": name, "ifGenerationMatch": "0"},
        content=data,
        content_type=content_type,
    )
    _ok(response, 200)


def copy(source: str, name: str, target: str) -> None:
    """Копія об'єкта `name` з `source` у `target` під тією самою назвою (у `target` його ще немає)."""
    response = _client().send(
        "POST",
        f"{_object(source, name)}/copyTo/b/{quote(target, safe='')}/o/{quote(name, safe='')}",
        params={"ifGenerationMatch": "0"},
    )
    _ok(response, 200)


def delete(bucket: str, name: str) -> None:
    """Стерти об'єкт `name` з `bucket`; його вже немає (404) — так само добре."""
    _ok(_client().send("DELETE", _object(bucket, name)), 204, 404)


def exists(bucket: str, name: str) -> bool:
    """Чи є об'єкт `name` у `bucket`."""
    return _ok(_client().send("GET", _object(bucket, name)), 200, 404).status_code == 200


def names(bucket: str) -> list[str]:
    """Назви всіх об'єктів у `bucket` (поточні версії), сторінками JSON API `objects.list` (`vn wipe`, deploy/012)."""
    found: list[str] = []
    params: dict[str, str] = {"fields": "items(name),nextPageToken"}
    while True:
        body = _ok(_client().send("GET", f"/storage/v1/b/{quote(bucket, safe='')}/o", params=params), 200).json()
        items = body.get("items", []) if isinstance(body, dict) else []
        found.extend(item["name"] for item in items if isinstance(item, dict) and isinstance(item.get("name"), str))
        token = body.get("nextPageToken") if isinstance(body, dict) else None
        if not isinstance(token, str) or not token:
            return found
        params = {**params, "pageToken": token}


def read(bucket: str, name: str) -> bytes:
    """Вміст об'єкта `name` з `bucket`; немає — StorageFailed HTTP 404."""
    return _ok(_client().send("GET", _object(bucket, name), params={"alt": "media"}), 200).content
