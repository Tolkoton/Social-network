"""Сторінка «Connected accounts» (`/accounts`; картка 74; слова — Docs/page-words.md, «Підключені акаунти»;
Docs/architecture.md, «Підключені акаунти»). Посилання на неї — з «Your apps» (`pages/agents.py`).

`GET /accounts` без живої сесії — 302 на `/signin?next=/accounts`. Із сесією — 200, `frame.HEADERS`: заголовок
`accounts.title`, рядок стану `#status`, список — рядок на кожен сервіс `auth/accounts.py: PROVIDERS` (назва
жирним і стан): підключений — «Connected» і обведена кнопка «Disconnect» (aria-label «Disconnect {сервіс}»; форма
`POST /accounts/СЕРВІС/off`); не підключений — головна кнопка «Connect …» (Instagram — «Connect Instagram
(professional accounts only)»: Meta відкриває стороннім сайтам лише професійні акаунти; форма `POST
/accounts/СЕРВІС`); сервіс без ID програми в config — «Not available yet» без кнопки. Обидві форми — поле `form`
(печатка `SIGNING_KEY` з номером вітрини сесії, `auth/flow.py: seal_payload`, діє `FORM_LIFETIME`, як у картці 19;
проти чужих сайтів). Скрипту немає: кожна кнопка — звичайна форма.

`POST /accounts/СЕРВІС` — форма рівно `form`. Сервіс не з переліку — 404 `absence`; без живої сесії чи з печаткою,
що не годиться, — сторінка входу `data-code="token"` (`session.stale`); інакше `auth/accounts.py: start` — 303 на
authorize сервісу, а сервіс не ввімкнено чи вже підключено — 303 на `/accounts`.

`GET /accounts/СЕРВІС/callback` — повернення від сервісу (`code`, `state` або `error`). Сервіс не з переліку — 404
`absence`; без живої сесії — 302 на вхід (`state` тоді минає сам). Інакше `auth/accounts.py: finish` з рядком сесії
cookie: підключено — 303 на `/accounts`; акаунт уже в іншої людини — сторінка 409 `data-code="taken"` і
`accounts.taken` у `#status`; відмова, скасування чи збій — 400 `data-code="refused"` і `accounts.refused`.

`POST /accounts/СЕРВІС/off` — форма рівно `form`; ті самі 404 і `token`; `auth/accounts.py: unlink` — 303 на
`/accounts`, а сервіс не підключено — сторінка відмови 400 `absence`.
"""

from html import escape

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import accounts, passkey
from vitryny.auth.flow import seal_payload, unseal_payload
from vitryny.out.errors import ErrorCode
from vitryny.out.values import Id, Link
from vitryny.pages import frame
from vitryny.pages.agents import FORM_LIFETIME
from vitryny.pages.session import cookie_name, needed, session, stale
from vitryny.pages.words import WORDS
from vitryny.store import db

PATH = "/accounts"
_FORM = frozenset({"owner", "issued_at"})
# Підсумок повернення від сервісу → слово в `#status` і код відповіді.
_SAID = {accounts.TAKEN: ("accounts.taken", 409), accounts.REFUSED: ("accounts.refused", 400)}


def page(request: Request) -> Response:
    """`GET /accounts`: без сесії — 302 на вхід; із сесією — рядки сервісів."""
    owner = session(request)
    if owner is None:
        return needed(PATH)
    return _page(Id("a", owner), None)


def connect(request: Request, provider: str, body: bytes) -> Response:
    """`POST /accounts/СЕРВІС`: 303 на authorize сервісу (чи на `/accounts`), вхід `token` чи 404 `absence`."""
    if provider not in accounts.PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = _owner(request, body)
    if owner is None:
        return stale(PATH)
    secret = request.cookies.get(cookie_name(), "")
    target = accounts.start(owner, secret, provider)
    return RedirectResponse(target or Link(PATH).url, status_code=303, headers=frame.HEADERS)


def callback(request: Request, provider: str) -> Response:
    """`GET /accounts/СЕРВІС/callback`: 303 на `/accounts` чи сторінка з підсумком `taken` / `refused`."""
    if provider not in accounts.PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = session(request)
    if owner is None:
        return needed(PATH)
    query = request.query_params
    number = Id("a", owner)
    result = accounts.finish(
        number,
        request.cookies.get(cookie_name(), ""),
        provider,
        query.get("code"),
        query.get("state"),
        "error" in query,
    )
    if result == accounts.LINKED:
        return RedirectResponse(Link(PATH).url, status_code=303, headers=frame.HEADERS)
    return _page(number, result)


def off(request: Request, provider: str, body: bytes) -> Response:
    """`POST /accounts/СЕРВІС/off`: 303 на `/accounts`, вхід `token` чи відмова `absence`."""
    if provider not in accounts.PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = _owner(request, body)
    if owner is None:
        return stale(PATH)
    if not accounts.unlink(owner, provider):
        return frame.refusal(ErrorCode.ABSENCE.value, "absence")
    return RedirectResponse(Link(PATH).url, status_code=303, headers=frame.HEADERS)


def _owner(request: Request, body: bytes) -> Id | None:
    """Вітрина живої сесії, коли форма — рівно `form` з її печаткою, не старшою за `FORM_LIFETIME`; інакше None."""
    owner = session(request)
    fields = passkey.form_fields(body, ("form",))
    if owner is None or fields is None:
        return None
    sealed = unseal_payload(fields["form"], _FORM, FORM_LIFETIME)
    if sealed is None or sealed["owner"] != owner:
        return None
    return Id("a", owner)


def _page(owner: Id, result: str | None) -> HTMLResponse:
    """Сторінка; `result` — підсумок повернення від сервісу (`data-code` і слово в `#status`)."""
    with db.connect() as conn:
        connected = set(accounts.linked(conn, owner))
    sealed = _attr(seal_payload({"owner": owner.value}).value)
    said = _SAID.get(result) if result is not None else None
    status = f"<p>{frame.word(said[0])}</p>" if said is not None else ""
    lines = [
        f"<h1>{frame.word('accounts.title')}</h1>",
        f'<div id="status" role="status" tabindex="-1">{status}</div>',
        '<ul class="apps">',
    ]
    for provider in accounts.PROVIDERS:
        lines += _row(provider, provider in connected, sealed)
    lines.append("</ul>")
    main = "<main>" if said is None else f'<main data-code="{_attr(str(result))}">'
    code = 200 if said is None else said[1]
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=code, headers=frame.HEADERS)


def _row(provider: str, connected: bool, sealed: str) -> list[str]:
    """Рядок сервісу: назва, тоді «Connected» і «Disconnect», «Connect …» чи «Not available yet»."""
    name = frame.word(f"accounts.name_{provider}")
    lines = [f'<li data-provider="{provider}"><p><strong>{name}</strong></p>']
    if connected:
        label = frame.word("apps.off_label", name=WORDS[f"accounts.name_{provider}"])
        lines += [
            f"<p>{frame.word('accounts.connected')}</p>",
            f'<form method="post" action="{PATH}/{provider}/off">',
            f'<input type="hidden" name="form" value="{sealed}">',
            f'<p><button type="submit" class="secondary" aria-label="{label}">{frame.word("apps.off")}</button></p>',
            "</form>",
        ]
    elif accounts.available(provider):
        lines += [
            f'<form method="post" action="{PATH}/{provider}">',
            f'<input type="hidden" name="form" value="{sealed}">',
            f'<p><button type="submit" class="primary">{frame.word(f"accounts.connect_{provider}")}</button></p>',
            "</form>",
        ]
    else:
        lines.append(f"<p>{frame.word('accounts.unavailable')}</p>")
    lines.append("</li>")
    return lines


def _attr(value: str) -> str:
    return escape(value, quote=True)
