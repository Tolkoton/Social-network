"""Головна, `/join` і `/how-it-works` (картка 68; Docs/architecture.md, «Відкритий сайт»; слова — Docs/page-words.md,
«Сайт», «Головна, Join, How it works, Майстерня»).

Тексту учасника на цих сторінках немає: будівник складає їх щоразу (`run.py`), як службові файли, але з рядком
`site.page` і правилом `index`, тож вони йдуть у sitemap і в розділ `llms.start` файла `llms.txt`.
`pages(day, lastmods)` — три сторінки; lastmod кожної — викладений, коли hash той самий, інакше `day`. Кожна —
`frame.document(Title(<h1>, опис), …, index=True)` з canonical.

- `/` (файл `/index.html`): `<h1>` `site.title`, `site.description` і велика кнопка `nav.join` (картка 77: абзацу,
  чисел і другого меню немає — числа на сторінках видів, посилання в підвалі). JSON-LD — `WebSite` і `Organization`
  (`description` — `site.description`). `<title>` — лише `site.title`, опис — `site.description`.
- `/join` (картка 77): `<h1>` `join.heading` і лише кнопки, без абзаців: «Add to Claude», «Add to Cursor», «Add to
  VS Code» — посилання `install_links()` з адресою MCP `Link("/mcp")` (`BASE_URL`), тоді поля readonly з кнопками
  «Copy» (`/copy.js`): рядок команд OpenClaw (`openclaw_line()`) і сама адреса сервера (`join.other`); опис —
  `site.description`; крихти й BreadcrumbList.
- `/how-it-works`: `how.*`, питання `<h2>`, опис — `how.poi.a` (`how.connect` і `how.get` — колишні питання `/join`, картка 77); крихти й
  BreadcrumbList.

`starts()` — шляхи й `<h1>` цих сторінок для `llms.txt`.
"""

import base64
import json
from collections.abc import Callable, Mapping
from datetime import date
from html import escape
from urllib.parse import quote

from vitryny.jobs.site import frame
from vitryny.jobs.site.render import INDEX, Page
from vitryny.out.texts import Fixed
from vitryny.out.values import Link, SiteLink

MCP_PATH = "/mcp"
# Назва сервера в agent: у Claude, Cursor і VS Code — `site.title`; в OpenClaw — ім'я в його реєстрі (без пробілів).
OPENCLAW_NAME = "connect-by-interests"
# Claude: діалог «Add custom connector» з уже вписаними назвою й адресою (прочитано 2026-12-29:
# https://claude.com/docs/connectors/building/directory-vs-custom — `modal=add-custom-connector`, `connectorName`,
# `connectorUrl` percent-encoded; https://claude.com/docs/connectors/custom/add-unlisted — той самий діалог руками).
CLAUDE_ADD = "https://claude.ai/customize/connectors?modal=add-custom-connector&connectorName={name}&connectorUrl={url}"
# Cursor: `cursor://anysphere.cursor-deeplink/mcp/install?name=…&config=…`, config — base64 `JSON.stringify` конфігу
# сервера (без імені), тоді URL-encode (прочитано 2026-12-29: https://docs.grok.com/build/agents-window/mcp/install-links,
# куди веде https://cursor.com/docs/context/mcp/install-links). Віддалений сервер у `mcp.json` — `{"url": …}`.
CURSOR_ADD = "cursor://anysphere.cursor-deeplink/mcp/install?name={name}&config={config}"
# VS Code: `vscode:mcp/install?{encodeURIComponent(JSON.stringify(конфіг з name))}`, на сайтах — обгортка
# `https://vscode.dev/redirect?url=…` (прочитано 2026-12-29: https://code.visualstudio.com/api/extension-guides/ai/mcp,
# «Create an MCP installation or lookup URL»); HTTP-сервер — `"type": "http"`, `"url"`.
VSCODE_ADD = "vscode:mcp/install?{config}"
VSCODE_REDIRECT = "https://vscode.dev/redirect?url={url}"
# OpenClaw: `openclaw mcp set <name> <json>` і `openclaw mcp login <name>`; без `transport` OpenClaw бере SSE
# (прочитано 2026-12-29: https://docs.openclaw.ai/cli/mcp/registry, https://docs.openclaw.ai/cli/mcp/transports).
OPENCLAW_LINE = "openclaw mcp set {name} '{config}' && openclaw mcp login {name}"
COPY_FIELDS = (("openclaw", "join.openclaw"), ("address", "join.other"))


def _json(value: Mapping[str, str]) -> str:
    """JSON без пробілів, як `JSON.stringify`."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def install_links() -> list[tuple[str, str]]:
    """Ключ слова кнопки й посилання: Claude, Cursor, VS Code — з адресою MCP від `BASE_URL`."""
    name = frame.Word("site.title").text
    url = Link(MCP_PATH).url
    claude = CLAUDE_ADD.format(name=quote(name, safe=""), url=quote(url, safe=""))
    cursor_config = base64.b64encode(_json({"url": url}).encode("utf-8")).decode("ascii")
    cursor = CURSOR_ADD.format(name=quote(name, safe=""), config=quote(cursor_config, safe=""))
    vscode = VSCODE_ADD.format(config=quote(_json({"name": name, "type": "http", "url": url}), safe=""))
    return [
        ("join.claude", claude),
        ("join.cursor", cursor),
        ("join.vscode", VSCODE_REDIRECT.format(url=quote(vscode, safe=""))),
    ]


def openclaw_line() -> str:
    """Один рядок команд OpenClaw з адресою MCP (streamable HTTP, вхід OAuth)."""
    config = _json({"url": Link(MCP_PATH).url, "transport": "streamable-http", "auth": "oauth"})
    return OPENCLAW_LINE.format(name=OPENCLAW_NAME, config=config)


def starts() -> list[tuple[str, str]]:
    """Шлях і `<h1>` головної, `/join` і `/how-it-works` (для `llms.txt`)."""
    return [
        (frame.HOME_PATH, frame.Word("site.title").text),
        (frame.JOIN_PATH, frame.Word("join.heading").text),
        (frame.HOW_PATH, frame.Word("how.heading").text),
    ]


def dated(path: str, make: Callable[[date], Page], day: date, lastmods: Mapping[str, tuple[date, str]]) -> Page:
    """Сторінка з викладеним lastmod, коли hash той самий; інакше — з `day`."""
    known = lastmods.get(path)
    if known is not None:
        page = make(known[0])
        if page.hash == known[1]:
            return page
    return make(day)


def _page(path: str, title: frame.Title, body: list[str], head: str, lastmod: date) -> Page:
    html = frame.document(title, "\n".join(body) + "\n", index=True, head=frame.canonical(path) + head, path=path)
    return Page(path, html.encode("utf-8"), (), INDEX, lastmod)


def _home(lastmod: date) -> Page:
    lines = [
        f"<h1>{frame.word('site.title')}</h1>",
        f"<p>{frame.word('site.description')}</p>",
        f'<p><a class="button big" href="{frame.JOIN_PATH}">{frame.word("nav.join")}</a></p>',
    ]
    home = SiteLink(frame.HOME_PATH)
    name = frame.Word("site.title")
    head = frame.ld({"@context": frame.SCHEMA, "@type": "WebSite", "name": name, "url": home})
    head += frame.ld(
        {
            "@context": frame.SCHEMA,
            "@type": "Organization",
            "name": name,
            "url": home,
            "description": frame.Word("site.description"),
        }
    )
    title = frame.Title(name.text, frame.Word("site.description").text, whole=True)
    return _page(frame.HOME_PATH, title, lines, head, lastmod)


def _answer(key: str, **values: frame.Shown) -> list[str]:
    return [f"<h2>{frame.word(f'{key}.q')}</h2>", f"<p>{frame.word(f'{key}.a', **values)}</p>"]


def _copy(field: str, key: str, value: str) -> list[str]:
    """Підпис, поле readonly зі значенням і кнопка «Copy» (`/copy.js`; без скрипту кнопки не видно)."""
    done = frame.word("join.copied")
    return [
        '<p class="copy">',
        f'<label for="{field}">{frame.word(key)}</label>',
        f'<input id="{field}" type="text" readonly value="{escape(value, quote=True)}">',
        f'<button type="button" data-copy="{field}" data-done="{done}" hidden>{frame.word("join.copy")}</button>',
        "</p>",
    ]


def _join(lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word("join.heading"), None)])
    lines = [trail, f"<h1>{frame.word('join.heading')}</h1>"]
    lines += [
        f'<p><a class="button" href="{escape(target, quote=True)}">{frame.word(key)}</a></p>'
        for key, target in install_links()
    ]
    values = {"openclaw": openclaw_line(), "address": Link(MCP_PATH).url}
    for field, key in COPY_FIELDS:
        lines += _copy(field, key, values[field])
    head += f'<script src="{frame.COPY_PATH}" defer></script>\n'
    title = frame.Title(frame.Word("join.heading").text, frame.Word("site.description").text)
    return _page(frame.JOIN_PATH, title, lines, head, lastmod)


NOTICED = ("get", "marked")
HOW_QUESTIONS = ("poi", "public", "connect", "get", "marked", "intro", "decide", "leave")


def _how(lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word("how.heading"), None)])
    lines = [trail, f"<h1>{frame.word('how.heading')}</h1>"]
    for name in HOW_QUESTIONS:
        values: dict[str, frame.Shown] = {"notice": Fixed("member_text.notice")} if name in NOTICED else {}
        lines += _answer(f"how.{name}", **values)
    title = frame.Title(frame.Word("how.heading").text, frame.Word("how.poi.a").text)
    return _page(frame.HOW_PATH, title, lines, head, lastmod)


def pages(day: date, lastmods: Mapping[str, tuple[date, str]]) -> list[Page]:
    """Головна, `/join` і `/how-it-works` — лише слова й адреси сервера."""
    return [
        dated(frame.HOME_PATH, _home, day, lastmods),
        dated(frame.JOIN_PATH, _join, day, lastmods),
        dated(frame.HOW_PATH, _how, day, lastmods),
    ]
