"""Сторінка «Your apps» (`/agents`; картка 18; слова — Docs/page-words.md, «Мої програми», з канви 2026-12-27).

`GET /agents` без живої сесії — 302 на `/signin?next=/agents`. Із сесією — 200, `Cache-Control: no-store`
(`frame.HEADERS`): заголовок «Your apps»; список програм вітрини (`auth/session.py: apps` — з невідкликаним token
kind access, refresh чи key), рядок — два рядки: назва (з реєстрації чи документа CIMD, очищена як на сторінці входу,
`pages/login.py: shown_name`, і екранована; назви немає — хост адреси програми) і «Last active: 27 December 2026»
(останній `last_seen` її token, UTC, дата словами); порожній — «No apps connected.». Колонки «вид» немає (уточнення
10a). Далі рядок «Your passkey is saved on one device only…», коли жоден ключ вітрини не синхронізується
(`passkey.backed_up`), рядок стану `#status` і обведена кнопка «Add a passkey on another device» (`static/apps.js`):
`navigator.credentials.create` з `user.id` — `showcase.user_handle` і `excludeCredentials` — ключі вітрини
(`auth/passkey.py: add_ceremony`; параметри — у `data-` форми), форма на `POST /passkey/add`. Вітрина без
`user_handle` (створена до картки 10a) кнопки не має.

`POST /passkey/add` — лише із сесією (без неї — 302 на вхід): `auth/passkey.py: add`; добре — 303 на `/agents`,
ні — та сама сторінка 400 з `data-code="rejection"` (скрипт: «Passkey not created. Please try again.»).

Кнопок «Disconnect» і посилання «Remove me from Connect by Interests» тут ще немає: вимкнення й видалення будують
свої картки (слова вже в `pages/words.py`).
"""

from datetime import datetime
from html import escape
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import passkey
from vitryny.auth import session as sessions
from vitryny.auth.flow import LIFETIME
from vitryny.out.errors import ErrorCode
from vitryny.out.texts import Fixed
from vitryny.out.values import Id, Link
from vitryny.pages import frame
from vitryny.pages.login import shown_host, shown_name
from vitryny.pages.session import HOME, needed, session

_SCRIPT = (Path(__file__).parent / "static" / "apps.js").read_bytes()
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def page(request: Request) -> Response:
    """`GET /agents`: без сесії — 302 на вхід; із сесією — список програм вітрини."""
    owner = session(request)
    if owner is None:
        return needed(HOME)
    return _page(Id("a", owner), None, 200)


def add(request: Request, body: bytes) -> Response:
    """`POST /passkey/add`: ще один ключ вітрини сесії; добре — 303 на `/agents`, ні — сторінка 400 `rejection`."""
    owner = session(request)
    if owner is None:
        return needed(HOME)
    number = Id("a", owner)
    if passkey.add(number, body):
        return RedirectResponse(Link(HOME).url, status_code=303, headers=frame.HEADERS)
    return _page(number, ErrorCode.REJECTION.value, 400)


def script() -> Response:
    """`/static/apps.js` сторінки «Your apps»."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def day(moment: datetime | None) -> str:
    """Дата словами англійською: «27 December 2026» (UTC); немає — порожньо."""
    if moment is None:
        return ""
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year}"


def _page(owner: Id, code: str | None, status: int) -> HTMLResponse:
    lines = [f"<h1>{frame.word('apps.title')}</h1>"]
    found = sessions.apps(owner)
    if found:
        lines.append('<ul class="apps">')
        for app in found:
            lines.append(f"<li><p><strong>{_name(app)}</strong></p>")
            if app.last_seen is not None:
                lines.append(f"<p>{frame.word('apps.last_active', date=day(app.last_seen))}</p>")
            lines.append("</li>")
        lines.append("</ul>")
    else:
        lines.append(f"<p>{frame.word('apps.empty')}</p>")
    keys = sessions.keys(owner)
    if not keys.backed_up:
        lines.append(f"<p>{frame.word('apps.one_device')}</p>")
    lines.append('<p id="status" role="status" tabindex="-1"></p>')
    adding = passkey.add_ceremony(owner, keys.ids)
    if adding is not None:
        ceremony = adding.ceremony
        lines += [
            '<div id="actions" hidden>',
            f'<p><button type="button" id="add" class="secondary">{frame.word("apps.add_passkey")}</button></p>',
            "</div>",
            f'<p hidden data-state="cancel">{frame.word("login.cancel_create")}</p>',
            f'<p hidden data-state="unsupported">{frame.word("login.noscript")}</p>',
            (
                f'<form id="add-form" method="post" action="/passkey/add" data-lifetime="{LIFETIME}"'
                f' data-challenge="{_attr(ceremony.challenge)}" data-rp-id="{_attr(ceremony.rp_id)}"'
                f' data-rp-name="{_attr(Fixed("webauthn.rp.name").text)}" data-timeout="{ceremony.timeout}"'
                f' data-user="{_attr(adding.user)}" data-name="{_attr(adding.name)}"'
                f' data-exclude="{_attr(" ".join(adding.exclude))}">'
            ),
            f'<input type="hidden" name="ceremony" value="{_attr(ceremony.sealed)}">',
            '<input type="hidden" name="credential" value="">',
            "</form>",
            '<script src="/static/apps.js"></script>',
        ]
    main = "<main>" if code is None else f'<main data-code="{_attr(code)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=frame.HEADERS)


def _name(app: sessions.App) -> str:
    """Назва програми для рядка: очищена й екранована; назви немає — хост її адреси (чи «this device»)."""
    name = shown_name(app.name)
    if name is not None:
        return escape(name, quote=True)
    host = shown_host(app.address or "")
    return frame.word("login.this_device") if host is None else escape(host, quote=True)


def _attr(value: str) -> str:
    return escape(value, quote=True)
