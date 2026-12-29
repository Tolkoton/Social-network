"""`vn upload` (картка 44): справжній малюнок у пам'яті (Pillow, група dev) на одноразову адресу `upload_link` чи
формою сторінки `/v/…`.

`--as ІМ'Я КАРТКА --sample png|bmp|jpeg|big|gif [--again]`: tool `upload_link` (token програми ІМ'Я), PUT файлу на
адресу; `--again` — другий PUT на ту саму адресу. `--page ІМ'Я КАРТКА --sample …`: tool `view_link` (та сама
програма ІМ'Я), `GET /v/…` під сесією `vn page signin --passkey ІМ'Я`, печатка форми «Add a picture» і `POST /v/…`
(multipart). Друкує коди, підсумок (відповідь PUT чи `data-code` сторінки), h- — з події `upload.used` (не з
відповіді: там його немає), і «карантин: є чи немає, оригінал: є чи немає» для об'єкта цього h-. Самого файлу не
друкує. Відмова сервера — код 0 (це відповідь сервера); не дійшли до сервера, немає посилання чи форми — код 1.

Зразки: `png`, `bmp`, `jpeg` — 96×64 з плавним переходом кольорів; `big` — PNG із випадкового шуму, більший за
межу Model Armor (`ARMOR_MAX_IMAGE_BYTES`); `gif` — GIF (Model Armor його не перевіряє, сервер каже `format`).
"""

import html
import io
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import psycopg
from PIL import Image

from vitryny.human import storage
from vitryny.settings.start import ARMOR_MAX_IMAGE_BYTES
from vitryny.store import db

SAMPLES = ("png", "bmp", "jpeg", "big", "gif")
_FORMATS = {"png": ("PNG", "image/png"), "bmp": ("BMP", "image/bmp"), "jpeg": ("JPEG", "image/jpeg"), "gif": ("GIF", "image/gif")}
_SEAL = re.compile(r'<form id="picture-form"[^>]*action="([^"]+)"[^>]*>\s*<input type="hidden" name="form" value="([^"]+)">')
_CODE = re.compile(r'<main data-code="([a-z_]+)">')
TIMEOUT = 120


@dataclass(frozen=True)
class Sample:
    data: bytes
    mime: str
    name: str


def sample(kind: str) -> Sample:
    """Справжній файл зразка `kind` у пам'яті."""
    if kind == "big":
        side = 1
        while side * side * 3 <= ARMOR_MAX_IMAGE_BYTES:
            side += 64
        noise = Image.frombytes("RGB", (side, side), os.urandom(side * side * 3))
        buffer = io.BytesIO()
        noise.save(buffer, format="PNG", compress_level=1)
        return Sample(buffer.getvalue(), "image/png", "big.png")
    form, mime = _FORMATS[kind]
    picture = Image.new("RGB", (96, 64))
    picture.putdata([(x * 2, y * 3, 160) for y in range(64) for x in range(96)])
    buffer = io.BytesIO()
    picture.save(buffer, format=form)
    return Sample(buffer.getvalue(), mime, f"sample.{kind}")


def _tool(http: httpx.Client, version: str, token: str, name: str, arguments: dict[str, object]) -> dict[str, object]:
    """`tools/call` з token програми: structuredContent (запис чи `{"error": …}`)."""
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": version,
        "Authorization": f"Bearer {token}",
    }
    response = http.post("/mcp", content=json.dumps(message).encode("utf-8"), headers=headers)
    try:
        found = response.json()["result"]["structuredContent"]
    except (ValueError, KeyError, TypeError):
        return {}
    return found if isinstance(found, dict) else {}


def _mark() -> int:
    """Останній seq журналу до запиту: подію `upload.used` шукаємо після нього."""
    with db.connect() as conn:
        row = conn.execute("SELECT coalesce(max(seq), 0) FROM event").fetchone()
    return int(row[0]) if row is not None and isinstance(row[0], int) else 0


def _event(after: int, card: str) -> tuple[list[str], list[str]] | None:
    """refs і codes останньої події `upload.used` картки `card` після seq `after`."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT refs, codes FROM event WHERE type = 'upload.used' AND seq > %s AND %s = ANY(refs)"
            " ORDER BY seq DESC LIMIT 1",
            (after, card),
        ).fetchone()
    if row is None or not isinstance(row[0], list) or not isinstance(row[1], list):
        return None
    return [str(item) for item in row[0]], [str(item) for item in row[1]]


def _report(after: int, card: str) -> None:
    """Подія `upload.used`: підсумок, h-, і де лежить об'єкт цього h-."""
    found = _event(after, card)
    if found is None:
        print("подія upload.used: немає")
        return
    refs, codes = found
    print(f"подія upload.used: refs {', '.join(refs)}; codes {', '.join(codes) or '—'}")
    h = next((ref for ref in refs if ref.startswith("h-")), None)
    print(f"h-: {h or 'немає'}")
    if h is None:
        print("карантин: немає, оригінал: немає (рядка human_text немає)")
        return
    with db.connect() as conn:
        row = conn.execute("SELECT object, kind, card FROM human_text WHERE id = %s", (h,)).fetchone()
    if row is None or not isinstance(row[0], str):
        print("human_text: рядка немає")
        return
    print(f"human_text: kind {row[1]}, card {row[2]}")
    where = storage.buckets()
    quarantine = "є" if storage.exists(where.quarantine, row[0]) else "немає"
    original = "є" if storage.exists(where.originals, row[0]) else "немає"
    print(f"карантин: {quarantine}, оригінал: {original}")


def _answer(response: httpx.Response) -> str:
    """Підсумок PUT: `state` чи код відмови з полем."""
    try:
        record = response.json()
    except ValueError:
        return "не JSON"
    if isinstance(record, dict) and isinstance(record.get("error"), dict):
        error = record["error"]
        field = error.get("field")
        return f"відмова: {error.get('code')}" + (f", поле {field}" if field else "")
    if isinstance(record, dict) and "state" in record:
        return f"state: {record['state']}" + ("" if set(record) == {"state"} else f" (ще поля: {sorted(record)})")
    return "не той запис"


def by_link(
    reach: Callable[[Callable[[str], int]], int], version: str, token: str, card: str, kind: str, again: bool
) -> int:
    """`vn upload --as`: `upload_link`, PUT зразка (і другий PUT з `--again`)."""
    made = sample(kind)
    print(f"зразок: {kind}, {made.mime}, байтів {len(made.data)} (межа {ARMOR_MAX_IMAGE_BYTES})")

    def send(base_url: str) -> int:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=TIMEOUT) as http:
            linked = _tool(http, version, token, "upload_link", {"card": card})
            address = linked.get("link")
            if not isinstance(address, str):
                print(f"upload_link: {json.dumps(linked, ensure_ascii=False)}")
                return 0 if "error" in linked else 1
            print(f"upload_link: посилання від BASE_URL: {'так' if address.startswith(base_url + '/u/') else 'ні'}")
            path = address[len(base_url) :]
            for attempt in (1, 2) if again else (1,):
                after = _mark()
                response = http.put(path, content=made.data, headers={"Content-Type": made.mime})
                print(f"PUT {attempt}: код {response.status_code}")
                print(f"підсумок: {_answer(response)}")
                _report(after, card)
            return 0

    try:
        return reach(send)
    except (psycopg.Error, storage.StorageFailed) as failed:
        print(f"vn upload: {type(failed).__name__}")
        return 1


def by_page(
    reach: Callable[[Callable[[str], int]], int], version: str, token: str, cookie: str, card: str, kind: str
) -> int:
    """`vn upload --page`: `view_link`, сторінка `/v/…` під сесією, форма «Add a picture» і `POST /v/…`."""
    made = sample(kind)
    print(f"зразок: {kind}, {made.mime}, байтів {len(made.data)} (межа {ARMOR_MAX_IMAGE_BYTES})")

    def send(base_url: str) -> int:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=TIMEOUT) as http:
            linked = _tool(http, version, token, "view_link", {"card": card})
            address = linked.get("link")
            if not isinstance(address, str) or not address.startswith(base_url + "/v/"):
                print(f"view_link: {json.dumps(linked, ensure_ascii=False)}")
                return 1
            shown = http.get(address[len(base_url) :], headers={"Cookie": cookie})
            print(f"GET /v/…: код {shown.status_code}")
            form = _SEAL.search(shown.text)
            if shown.status_code != 200 or form is None:
                print("форми «Add a picture» на сторінці немає")
                return 1
            after = _mark()
            sent = http.post(
                html.unescape(form.group(1)),
                data={"form": html.unescape(form.group(2))},
                files={"picture": (made.name, made.data, made.mime)},
                headers={"Cookie": cookie},
            )
            code = _CODE.search(sent.text)
            print(f"POST /v/…: код {sent.status_code}")
            print(f"підсумок: {code.group(1) if code else 'немає коду сторінки'}")
            _report(after, card)
            return 0

    try:
        return reach(send)
    except (psycopg.Error, storage.StorageFailed) as failed:
        print(f"vn upload: {type(failed).__name__}")
        return 1
