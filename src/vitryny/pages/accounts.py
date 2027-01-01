"""Сторінка «Connected accounts» (`/accounts`; картка 74; слова — Docs/page-words.md, «Підключені акаунти»;
Docs/architecture.md, «Підключені акаунти»). Посилання на неї — з «Your apps» (`pages/agents.py`).

`GET /accounts` без живої сесії — 302 на `/signin?next=/accounts`. Із сесією — 200, `frame.HEADERS`: заголовок
`accounts.title`, рядок стану `#status`, список — рядок на кожен сервіс `auth/accounts.py: PROVIDERS`, який
ввімкнено (`available`) чи вже підключено до вітрини (картка 86: сервісу без ID програми в config і без підключення на
сторінці немає; підключений лишається з «Disconnect», щоб людина могла від'єднати своє) (назва жирним; сервіс не з `TRUST_PROVIDERS` — Google, картка 84 — під нею `accounts.no_trust`: лише для входу; тоді стан): підключений — «Connected» і обведена кнопка «Disconnect» (aria-label «Disconnect {сервіс}»; форма
`POST /accounts/СЕРВІС/off`); не підключений — головна кнопка «Connect …» (Instagram — «Connect Instagram
(professional accounts only)»: Meta відкриває стороннім сайтам лише професійні акаунти; форма `POST
/accounts/СЕРВІС`). Обидві форми — поле `form`
(печатка `SIGNING_KEY` з номером вітрини сесії, `auth/flow.py: seal_payload`, діє `FORM_LIFETIME`, як у картці 19;
проти чужих сайтів). Скрипту немає: кожна кнопка — звичайна форма.

`POST /accounts/СЕРВІС` — форма рівно `form`. Сервіс не з переліку — 404 `absence`; без живої сесії чи з печаткою,
що не годиться, — сторінка входу `data-code="token"` (`session.stale`); інакше `auth/accounts.py: start` — 303 на
authorize сервісу, а сервіс не ввімкнено чи вже підключено — 303 на `/accounts`.

`GET /accounts/СЕРВІС/callback` — повернення від сервісу (`code`, `state` або `error`) і для підключення, і для входу
(картка 80: одна адреса на сервіс). Сервіс не з переліку — 404 `absence`. Інакше `auth/accounts.py: back` з вітриною
живої сесії (чи None) і рядком cookie. Підключення: без живої сесії чи `state` невідомий без сесії — 302 на вхід;
підключено — 303 на `/accounts`; акаунт уже в іншої людини — сторінка 409 `data-code="taken"` і `accounts.taken` у
`#status`; відмова, скасування чи збій — 400 `data-code="refused"` і `accounts.refused`. Вхід: agent — 303 на адресу
програми з `code`, `state` і `iss` (`pages/login.py: issued`), не вдалося — «Sign-in failed» (`login.rejected`, 400);
сторінки — cookie сесії й 303 на `next` (`pages/session.py: signed`), не вдалося — сторінка входу 400
`data-code="rejection"` з реченням про сервіс (картка 85, `pages/session.py: declined`). Agent, не вдалося (картка
85): запит `/authorize` ще чекає — сторінка входу того самого запиту 400 з реченням про сервіс (`login.page` з
`service`), уже ні — «Sign-in failed». Без живої сесії разовий рядок браузера після входу agent чи невдачі знято
(`forget`). Підтвердження видалення вітрини без passkey (картка 87, `pages/delete.py`): `Confirmed` — видалення й
екран «You’ve been removed…» (`delete.confirmed`), `Unconfirmed` — сторінка видалення 400 з реченням про сервіс
(`delete.unconfirmed`), без сесії — 302 на вхід. Кожна невдача — рядок журналу `auth/accounts.py: failed`.

`POST /signin/СЕРВІС` (картка 80, `begin`) — кнопка «Continue with …» сторінки входу: форма рівно `flow` (печатка
запиту authorize, `/authorize`) чи рівно `journey` (печатка з шляхом сторінок, `/signin`, діє `LIFETIME`; картка 82:
шлях від браузера не йде на сторінку відкритим текстом). Сервіс не для входу чи не ввімкнено — 404
`absence`. Заголовок `Origin` мусить бути адресою сервера (`BASE_URL`): форму з чужого сайту, що сама веде людину до
сервісу й назад із кодом для чужої програми, не прийнято. Форма, `Origin` чи печатка не годяться — рядок журналу
(`failed`, крок `start`: `form`, `seal`, `origin`) і «Sign-in failed» (`flow`) чи сторінка входу 400 `rejection` з
реченням про сервіс (`journey`, картка 85). Інакше `auth/accounts.py: signin_start` з рядком cookie браузера:
cookie сесії вже є — її рядок (жива сесія лишається), немає — новий разовий рядок (`ids.secret()`) у тій самій cookie
(`pages/session.py: keep`; Firebase Hosting пропускає лише її), — і 303 на authorize сервісу.

`POST /accounts/СЕРВІС/off` — форма рівно `form`; ті самі 404 і `token`; `auth/accounts.py: unlink` — 303 на
`/accounts`; сервіс не підключено — сторінка відмови 400 `absence`; це останній спосіб входу (картка 80: акаунт
сервісу входу, інших таких і passkey немає) — сторінка 409 `data-code="last"`, у `#status` — `accounts.last` і під ним
посилання «Your apps» (`apps.title`) на `/agents`, де є «Add a passkey» (картка 87: у вітрини ще немає ключа).
"""

import re
from html import escape
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import accounts, passkey
from vitryny.auth.flow import seal_payload, unseal_payload
from vitryny.base import ids
from vitryny.out.errors import ErrorCode
from vitryny.out.values import Id, Link
from vitryny.pages import delete, frame, login
from vitryny.pages.agents import FORM_LIFETIME
from vitryny.pages.session import (
    HOME,
    cookie_name,
    declined,
    forget,
    journey_path,
    keep,
    needed,
    session,
    signed,
    stale,
)
from vitryny.pages.words import WORDS
from vitryny.store import db

PATH = "/accounts"
_FORM = frozenset({"owner", "issued_at"})
_BINDING = re.compile(r"[A-Za-z0-9_-]{43}")  # рядок cookie, придатний прив'язати `state` входу: як `ids.secret()`
# Підсумок повернення від сервісу чи відключення → слово в `#status` і код відповіді.
_SAID = {
    accounts.TAKEN: ("accounts.taken", 409),
    accounts.REFUSED: ("accounts.refused", 400),
    accounts.LAST: ("accounts.last", 409),
}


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


def begin(request: Request, provider: str, body: bytes) -> Response:
    """`POST /signin/СЕРВІС` (картка 80): 303 на authorize сервісу, 404 `absence` чи сторінка відмови входу."""
    if provider not in accounts.SIGNIN_PROVIDERS or not accounts.available(provider):
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    for_agent = passkey.form_fields(body, ("flow",))
    for_pages = None if for_agent is not None else passkey.form_fields(body, ("journey",))
    opened = journey_path(for_pages["journey"]) if for_pages is not None else None
    target = opened or HOME
    binding = request.cookies.get(cookie_name(), "")
    fresh = _BINDING.fullmatch(binding) is None
    if fresh:
        binding = ids.secret()
    url = None
    if for_agent is None and for_pages is None:
        accounts.failed(provider, "start", "form")
    elif for_agent is None and opened is None:
        accounts.failed(provider, "start", "seal")
    elif not _same_origin(request):
        accounts.failed(provider, "start", "origin")
    else:
        url = accounts.signin_start(
            provider,
            binding,
            for_agent["flow"] if for_agent is not None else None,
            opened,
        )
        if url is None:
            accounts.failed(provider, "start", "seal")
    if url is None:
        return declined(target, provider, False) if for_pages is not None else login.rejected()
    response = RedirectResponse(url, status_code=303, headers=frame.HEADERS)
    return keep(response, binding) if fresh else response


def callback(request: Request, provider: str) -> Response:
    """`GET /accounts/СЕРВІС/callback`: підключення — 303 на `/accounts`, вхід чи сторінка з підсумком; вхід через
    сервіс — 303 на адресу програми чи на `next` з cookie сесії, або сторінка відмови входу."""
    if provider not in accounts.PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = session(request)
    number = None if owner is None else Id("a", owner)
    query = request.query_params
    result = accounts.back(
        number,
        request.cookies.get(cookie_name(), ""),
        provider,
        query.get("code"),
        query.get("state"),
        query.get("error"),
    )
    if isinstance(result, passkey.Created):
        return _unbound(login.issued(result), number)
    if isinstance(result, passkey.Session):
        return signed(result)
    if isinstance(result, accounts.Declined):
        return _unbound(_declined(result), number)
    if isinstance(result, accounts.Confirmed):
        return delete.confirmed(result)
    if isinstance(result, accounts.Unconfirmed):
        return delete.unconfirmed(number, result) if number is not None else needed(delete.PATH)
    if result == accounts.SIGNED_OUT or number is None:
        return needed(PATH)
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
    result = accounts.unlink(owner, provider)
    if result == accounts.ABSENT:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence")
    if result == accounts.LAST:
        return _page(owner, result)
    return RedirectResponse(Link(PATH).url, status_code=303, headers=frame.HEADERS)


def _declined(result: accounts.Declined) -> Response:
    """Вхід через сервіс не вдався (картка 85): сторінки — `/signin` з реченням про сервіс; agent — сторінка входу
    того самого запиту з реченням, а запиту вже немає — «Sign-in failed»."""
    service = (result.provider, result.cancelled)
    if not result.for_agent:
        return declined(result.next, *service)
    return login.page(result.flow, service) if result.flow is not None else login.rejected()


def _same_origin(request: Request) -> bool:
    """Заголовок `Origin` — адреса сервера (схема й хост `BASE_URL`): форму надіслала наша сторінка."""
    base = urlsplit(Link("").url)
    return request.headers.get("origin") == f"{base.scheme}://{base.netloc}"


def _unbound(response: Response, owner: Id | None) -> Response:
    """Без живої сесії — зняти разовий рядок браузера, що прив'язував `state` входу."""
    return forget(response) if owner is None else response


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
    if result == accounts.LAST:
        status += f'<p class="alone"><a href="/agents">{frame.word("apps.title")}</a></p>'
    lines = [
        f"<h1>{frame.word('accounts.title')}</h1>",
        f'<div id="status" role="status" tabindex="-1">{status}</div>',
        '<ul class="apps">',
    ]
    for provider in accounts.PROVIDERS:
        if provider in connected or accounts.available(provider):
            lines += _row(provider, provider in connected, sealed)
    lines.append("</ul>")
    main = "<main>" if said is None else f'<main data-code="{_attr(str(result))}">'
    code = 200 if said is None else said[1]
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=code, headers=frame.HEADERS)


def _row(provider: str, connected: bool, sealed: str) -> list[str]:
    """Рядок сервісу (ввімкненого чи підключеного): назва (для Google — ще «For signing in only…»), тоді «Connected» і
    «Disconnect» чи «Connect …»."""
    name = frame.word(f"accounts.name_{provider}")
    lines = [f'<li data-provider="{provider}"><p><strong>{name}</strong></p>']
    if provider not in accounts.TRUST_PROVIDERS:
        lines.append(f"<p>{frame.word('accounts.no_trust')}</p>")
    if connected:
        label = frame.word("apps.off_label", name=WORDS[f"accounts.name_{provider}"])
        lines += [
            f"<p>{frame.word('accounts.connected')}</p>",
            f'<form method="post" action="{PATH}/{provider}/off">',
            f'<input type="hidden" name="form" value="{sealed}">',
            f'<p><button type="submit" class="secondary" aria-label="{label}">{frame.word("apps.off")}</button></p>',
            "</form>",
        ]
    else:
        lines += [
            f'<form method="post" action="{PATH}/{provider}">',
            f'<input type="hidden" name="form" value="{sealed}">',
            f'<p><button type="submit" class="primary">{frame.word(f"accounts.connect_{provider}")}</button></p>',
            "</form>",
        ]
    lines.append("</li>")
    return lines


def _attr(value: str) -> str:
    return escape(value, quote=True)
