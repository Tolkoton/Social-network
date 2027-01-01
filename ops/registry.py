"""`vn registry` (картка 71): запис MCP server мережі в офіційному MCP Registry — `deploy/registry/server.json`.

Публікує запис Сонько за `deploy/015-mcp-registry.md` (`mcp-publisher`); `vn` лише звіряє файл і читає реєстр.
Правила схеми `https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json` (прочитано 2026-12-27)
перелічено тут: схеми не качає й `jsonschema` не тягне.

- `check` — ті самі поля з коду й профілю: `title` = `TEXTS["mcp.server.title"]`, `description` = `site.description`
  слів сайту (`jobs/site/words.py`), `version` = `vitryny.__version__`, `websiteUrl` = `SITE_URL` + `/join`,
  `remotes` — один `streamable-http` на `BASE_URL` + `/mcp`, `name` — хост `SITE_URL` задом наперед + `/mcp`.
  Звіряє з файлом: «збіг», або на кожне поле «ПОЛЕ: у файлі …, має бути …», код 1; ще — `name` за шаблоном схеми,
  `title` і `description` 1–100 знаків, зайві чи відсутні ключі.
- `show` — `GET REGISTRY/v0.1/servers?search=НАЗВА` без входу (НАЗВА — `name` з файлу), лише записи з `server.name`
  рівно НАЗВА: `version`, `status`, `isLatest`, `publishedAt` з `_meta."io.modelcontextprotocol.registry/official"`
  і адреси `remotes`; немає — «у реєстрі немає», код 1; збій мережі — `ready.reason`, код 1.
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

import vitryny
from ops import ready
from vitryny.base import config
from vitryny.jobs.site.words import WORDS as SITE_WORDS
from vitryny.out.texts import TEXTS

FILE = Path(__file__).resolve().parent.parent / "deploy" / "registry" / "server.json"
SCHEMA = "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json"
REGISTRY = "https://registry.modelcontextprotocol.io"
OFFICIAL = "io.modelcontextprotocol.registry/official"
KEYS = ("$schema", "name", "title", "description", "version", "websiteUrl", "remotes")
_NAME = re.compile(r"[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+")
_TEXT_MAX = 100  # `title` і `description` — 1–100 знаків (схема)
_TIMEOUT = 30.0


class FileUnreadable(Exception):
    """`deploy/registry/server.json` немає чи він не об'єкт JSON."""


def _read() -> dict[str, object]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise FileUnreadable(f"{FILE.name}: {type(error).__name__}") from error
    if not isinstance(data, dict):
        raise FileUnreadable(f"{FILE.name}: не об'єкт JSON")
    return data


def expected() -> dict[str, object]:
    """Поля запису, як їх складають код і профіль (`SITE_URL`, `BASE_URL`)."""
    settings = config.load()
    host = urlsplit(settings.site_url).hostname or ""
    return {
        "$schema": SCHEMA,
        "name": ".".join(reversed(host.split("."))) + "/mcp",
        "title": TEXTS["mcp.server.title"],
        "description": SITE_WORDS["site.description"],
        "version": vitryny.__version__,
        "websiteUrl": settings.site_url + "/join",
        "remotes": [{"type": "streamable-http", "url": settings.base_url + "/mcp"}],
    }


def _shown(value: object) -> str:
    return "немає" if value is None else json.dumps(value, ensure_ascii=False)


def _schema_rules(data: dict[str, object]) -> list[str]:
    """Правила схеми, перелічені в картці: шаблон `name`, довжина `title` і `description`, ключі."""
    found: list[str] = []
    name = data.get("name")
    if not isinstance(name, str) or _NAME.fullmatch(name) is None:
        found.append(f"name: {_shown(name)} не за шаблоном ^[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+$")
    for key in ("title", "description"):
        text = data.get(key)
        if not isinstance(text, str) or not 1 <= len(text) <= _TEXT_MAX:
            size = len(text) if isinstance(text, str) else "немає"
            found.append(f"{key}: {size} знаків, має бути 1–{_TEXT_MAX}")
    found += [f"{key}: зайвий ключ" for key in data if key not in KEYS]
    found += [f"{key}: ключа немає" for key in KEYS if key not in data]
    return found


def check() -> int:
    """vn registry check: «збіг» чи розбіжності полів і порушення правил схеми, код 1."""
    try:
        data = _read()
        want = expected()
    except (FileUnreadable, config.ConfigRefused) as refused:
        print(f"vn registry check: {refused}", file=sys.stderr)
        return 1
    found = [
        f"{key}: у файлі {_shown(data.get(key))}, має бути {_shown(value)}"
        for key, value in want.items()
        if data.get(key) != value
    ]
    found += _schema_rules(data)
    if not found and list(data) != list(KEYS):
        found.append(f"порядок ключів: {', '.join(data)}, має бути {', '.join(KEYS)}")
    if not found:
        print("збіг")
        return 0
    for line in found:
        print(line)
    print(f"розбіжностей: {len(found)}")
    return 1


def show() -> int:
    """vn registry show: записи з `server.name` рівно `name` файлу; немає — «у реєстрі немає», код 1."""
    try:
        name = _read().get("name")
    except FileUnreadable as refused:
        print(f"vn registry show: {refused}", file=sys.stderr)
        return 1
    if not isinstance(name, str):
        print("vn registry show: name у файлі не рядок", file=sys.stderr)
        return 1
    try:
        response = httpx.get(f"{REGISTRY}/v0.1/servers", params={"search": name}, timeout=_TIMEOUT)
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        print(f"vn registry show: реєстр — {ready.reason(error)}", file=sys.stderr)
        return 1
    entries = [
        entry
        for entry in (body.get("servers") or [] if isinstance(body, dict) else [])
        if isinstance(entry, dict) and isinstance(entry.get("server"), dict) and entry["server"].get("name") == name
    ]
    if not entries:
        print(f"{name}: у реєстрі немає")
        return 1
    for entry in entries:
        server = entry["server"]
        meta = (entry.get("_meta") or {}).get(OFFICIAL) or {}
        print(f"name: {server.get('name')}")
        print(f"version: {server.get('version')}")
        print(f"status: {meta.get('status')}")
        print(f"isLatest: {_shown(meta.get('isLatest'))}")
        print(f"publishedAt: {meta.get('publishedAt')}")
        for remote in server.get("remotes") or []:
            if isinstance(remote, dict):
                print(f"remote: {remote.get('type')} {remote.get('url')}")
    print(f"записів: {len(entries)}")
    return 0
