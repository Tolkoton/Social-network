"""Сторінка «Your apps» (`/agents`; картка 18; слова — Docs/page-words.md, «Мої програми», з канви 2026-12-27).

`GET /agents` без живої сесії — 302 на `/signin?next=/agents`. Із сесією — 200, `Cache-Control: no-store`
(`frame.HEADERS`): заголовок «Your apps»; список програм вітрини (`auth/session.py: apps` — з невідкликаним token
kind access, refresh чи key), рядок — два рядки: назва (з реєстрації чи документа CIMD, очищена як на сторінці входу,
`pages/login.py: shown_name`, і екранована; назви немає — хост адреси програми; код для Muse, kind key, — «Muse (via
code)», картка 20) і «Last active: 27 December 2026»
(останній `last_seen` її token, UTC, дата словами); порожній — «No apps connected.». Колонки «вид» немає (уточнення
10a). Далі рядок «Your passkey is saved on one device only…», коли ключі є, але жоден не синхронізується
(`passkey.backed_up`; вітрина, що ввійшла лише через сервіс, картка 80, ключів не має — рядка немає), рядок стану `#status` і обведена кнопка «Add a passkey on another device» (`static/apps.js`;
ключів ще немає — «Add a passkey», картка 87):
`navigator.credentials.create` з `user.id` — `showcase.user_handle` і `excludeCredentials` — ключі вітрини
(`auth/passkey.py: add_ceremony`; параметри — у `data-` форми), форма на `POST /passkey/add`. Вітрина без
`user_handle` (створена до картки 10a) кнопки не має.

`POST /passkey/add` — лише із сесією (без неї — 302 на вхід): `auth/passkey.py: add`; добре — 303 на `/agents`,
ні — та сама сторінка 400 з `data-code="rejection"` (скрипт: «Passkey not created. Please try again.»).

Вимкнення (картка 19): у кожному рядку — форма `POST /agents/off` з полями `client` (k-…) і `form` (печатка
`SIGNING_KEY` з номером вітрини сесії й часом, `auth/flow.py: seal_payload`, діє `FORM_LIFETIME` — годину; проти
чужих сайтів) і обведена кнопка «Disconnect» з aria-label «Disconnect {name}». Під нею схований блок підтвердження в
рамці: «Disconnect “{name}”? …», головна кнопка «Disconnect» і `.link` «Cancel»; схований рядок «“{name}” has been
disconnected.». Скрипт (`static/apps.js`) відкриває підтвердження в рядку й шле форму сам; без скрипту кнопка рядка
шле форму одразу. `#status` — одразу під заголовком (банер згори).

`POST /agents/off` — форма рівно `client` і `form` (`auth/passkey.py: form_fields`). Без живої сесії, з чужою,
підробленою чи старою печаткою чи з іншими полями — сторінка входу `/signin?next=/agents` з `data-code="token"`
(400; «Time’s up. Sign in again.»), нічого не змінено. `client` не номер k- чи в цієї вітрини немає невідкликаного
token цієї програми — сторінка відмови 400 `absence` («This page no longer exists»). Інакше — `auth/session.py:
disconnect` (token access, refresh і key програми для цієї вітрини відкликано, подія `client.disconnected`) і 303 на
`/agents`.

Унизу — посилання окремим рядком «Connected accounts» (`apps.accounts`) на `/accounts` (картка 74,
`pages/accounts.py`), під ним окремим рядком «Remove me from Connect by Interests» (`apps.delete`) на сторінку підтвердження
`/showcase/delete` (картка 56, `pages/delete.py`).
"""

from datetime import datetime
from html import escape
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import passkey
from vitryny.auth import session as sessions
from vitryny.auth.flow import LIFETIME, seal_payload, unseal_payload
from vitryny.auth.token import KEY_KIND
from vitryny.out.errors import ErrorCode
from vitryny.out.texts import Fixed
from vitryny.out.values import Id, Link
from vitryny.pages import frame
from vitryny.pages.login import shown_host, shown_name
from vitryny.pages.session import HOME, needed, session, stale
from vitryny.pages.words import WORDS

FORM_LIFETIME = 3600  # секунд: скільки діє печатка `form` кнопки «Disconnect»

_FORM = frozenset({"owner", "issued_at"})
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


def off(request: Request, body: bytes) -> Response:
    """`POST /agents/off`: вимкнути програму `client` вітрини сесії; 303 на `/agents`, `token` чи `absence`."""
    owner = session(request)
    fields = passkey.form_fields(body, ("client", "form"))
    if owner is None or fields is None:
        return stale(HOME)
    sealed = unseal_payload(fields["form"], _FORM, FORM_LIFETIME)
    if sealed is None or sealed["owner"] != owner:
        return stale(HOME)
    try:
        client = Id("k", fields["client"])
    except ValueError:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence")
    if not sessions.disconnect(Id("a", owner), client):
        return frame.refusal(ErrorCode.ABSENCE.value, "absence")
    return RedirectResponse(Link(HOME).url, status_code=303, headers=frame.HEADERS)


def script() -> Response:
    """`/static/apps.js` сторінки «Your apps»."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def day(moment: datetime | None) -> str:
    """Дата словами англійською: «27 December 2026» (UTC); немає — порожньо."""
    if moment is None:
        return ""
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year}"


def _page(owner: Id, code: str | None, status: int) -> HTMLResponse:
    lines = [f"<h1>{frame.word('apps.title')}</h1>", '<p id="status" role="status" tabindex="-1"></p>']
    found = sessions.apps(owner)
    if found:
        sealed = _attr(seal_payload({"owner": owner.value}).value)
        lines.append('<ul class="apps">')
        for app in found:
            lines += _row(app, sealed)
        lines.append("</ul>")
    else:
        lines.append(f"<p>{frame.word('apps.empty')}</p>")
    keys = sessions.keys(owner)
    if keys.ids and not keys.backed_up:
        lines.append(f"<p>{frame.word('apps.one_device')}</p>")
    adding = passkey.add_ceremony(owner, keys.ids)
    if adding is not None:
        ceremony = adding.ceremony
        added = "apps.add_passkey" if keys.ids else "apps.add_first_passkey"  # картка 87: перший ключ — не «another»
        lines += [
            '<div id="actions" hidden>',
            f'<p><button type="button" id="add" class="secondary">{frame.word(added)}</button></p>',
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
        ]
    lines.append(f'<p class="alone"><a href="/accounts">{frame.word("apps.accounts")}</a></p>')
    lines.append(f'<p class="alone"><a href="/showcase/delete">{frame.word("apps.delete")}</a></p>')
    if found or adding is not None:
        lines.append('<script src="/static/apps.js"></script>')
    main = "<main>" if code is None else f'<main data-code="{_attr(code)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=frame.HEADERS)


def _row(app: sessions.App, sealed: str) -> list[str]:
    """Рядок програми: назва, «Last active», форма вимкнення з кнопкою, схованим підтвердженням і рядком «вимкнено»."""
    name = _name(app)
    lines = [f"<li><p><strong>{_attr(name)}</strong></p>"]
    if app.last_seen is not None:
        lines.append(f"<p>{frame.word('apps.last_active', date=day(app.last_seen))}</p>")
    lines += [
        f'<form class="off" method="post" action="/agents/off" data-lifetime="{FORM_LIFETIME}">',
        f'<input type="hidden" name="client" value="{_attr(app.client.value)}">',
        f'<input type="hidden" name="form" value="{sealed}">',
        (
            f'<p><button type="submit" class="secondary" data-off aria-label="{frame.word("apps.off_label", name=name)}">'
            f"{frame.word('apps.off')}</button></p>"
        ),
        '<div class="confirm" data-confirm hidden>',
        f'<p tabindex="-1" data-ask>{frame.word("apps.off_ask", name=name)}</p>',
        f'<p><button type="submit" class="primary" data-yes>{frame.word("apps.off")}</button></p>',
        f'<p class="alone"><button type="button" class="link" data-cancel>{frame.word("apps.cancel")}</button></p>',
        "</div>",
        f"<p hidden data-done>{frame.word('apps.off_done', name=name)}</p>",
        "</form>",
        "</li>",
    ]
    return lines


def _name(app: sessions.App) -> str:
    """Назва програми для рядка (не екранована): код для Muse — «Muse (via code)»; інакше очищена назва, а назви
    немає — хост її адреси (чи «this device»)."""
    if app.kind == KEY_KIND:
        return WORDS["apps.muse"]
    name = shown_name(app.name)
    if name is not None:
        return name
    host = shown_host(app.address or "")
    return WORDS["login.this_device"] if host is None else host


def _attr(value: str) -> str:
    return escape(value, quote=True)
