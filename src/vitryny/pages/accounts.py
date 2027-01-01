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

Незнайомий акаунт (картка 88): вхід через сервіс з акаунтом, якого немає в мережі, вітрини не створює —
повернення дає сторінку вибору 200 (`_choice`, `<main data-code="choice" data-provider="СЕРВІС">`): заголовок
`choice.title`, рядок `choice.line`, головна кнопка «New here? Create my point of interest with …» (`POST
/signin/СЕРВІС/new`) і обведена «I already have one — sign in to add … to it» (`POST /signin/СЕРВІС/add`); обидві
форми — рівно поле `pending` (печатка `auth/accounts.py: pending_seal`), `Origin` — сервер (`choose`). Cookie
браузера тут не знято: до неї прив'язано печатку. `new` — нова вітрина й далі як після входу; `add` — сторінка «Sign
in to add …» (`pages/session.py: adding`): passkey (`POST /signin`, печатка церемонії з `adding` — `signin`) і кнопки
інших сервісів з полем `adding` (`begin` → `_begin_adding`, той самий сервіс — ні). Вдалося — незнайомий акаунт у
вітрині, тоді сесія й `next` чи код програмі; ні — та сама сторінка 400 з реченням (`_unattached`: `login.said` про
інший сервіс, `choice.other_account`, `choice.unknown`, `accounts.taken` чи рядок скрипта за `data-code`). Печатка,
що вже не годиться (строк `STATE_LIFETIME`, інший cookie), — сторінка входу `token` («Time’s up. Sign in again.»).

`GET /accounts/СЕРВІС/callback` — повернення від сервісу (`code`, `state` або `error`) і для підключення, і для входу
(картка 80: одна адреса на сервіс). Сервіс не з переліку — 404 `absence`. Інакше `auth/accounts.py: back` з вітриною
живої сесії (чи None) і рядком cookie. Підключення: без живої сесії чи `state` невідомий без сесії — 302 на вхід;
підключено — 303 на `/accounts`; акаунт уже в іншої вітрини active — сторінка злиття (картка 89, нижче), не active —
сторінка 409 `data-code="taken"` і `accounts.taken` у `#status`; відмова, скасування чи збій — 400 `data-code="refused"` і `accounts.refused`. Вхід: agent — 303 на адресу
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

Двійник (картка 89, `auth/merge.py`): підключення з акаунтом, що вже належить іншій вітрині active (`Twin`), —
не відмова, а сторінка злиття 200 (`_twin`, `<main data-code="merge" data-provider="СЕРВІС">`): заголовок
`merge.title`, рядок `merge.line`, список — що переїде з тієї вітрини в цю (`merge.cards`, `merge.apps`,
`merge.subscriptions`, `merge.ideas`, `merge.votes`; `auth/merge.py: preview`), тоді форма `POST
/accounts/СЕРВІС/merge` з полем `merge` (печатка `SIGNING_KEY`: вітрина сесії, двійник, сервіс і `key` акаунта, діє
`FORM_LIFETIME`, як печатка сторінки видалення) і головною кнопкою «Merge into this one» (`merge.button`) та обведеним
посиланням «Cancel» (`merge.cancel`) на `/accounts`. У обох уже є акаунти того самого сервісу (різні) — сторінка
`/accounts` 409 `data-code="both"` з `merge.both` у `#status` («Both have a {Service} account. Disconnect one
first.»), нічого не змінено. `POST /accounts/СЕРВІС/merge` — форма рівно `merge`: сервіс не з переліку — 404
`absence`; без живої сесії, печатка не годиться, не цієї вітрини чи не цього сервісу — сторінка входу `token`
(`session.stale`); `auth/merge.py: merge` — злито: сторінка `/accounts` 200 `data-code="merged"` з `merge.done`;
`Both` — 409 `both`, як вище; двійник уже не active чи акаунт уже не в нього — 400 `refused` (`accounts.refused`).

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

from vitryny.auth import accounts, merge, passkey
from vitryny.auth.flow import seal_payload, unseal_payload
from vitryny.base import ids
from vitryny.out.errors import ErrorCode
from vitryny.out.values import Id, Link
from vitryny.pages import delete, frame, login
from vitryny.pages.agents import FORM_LIFETIME
from vitryny.pages.login import said
from vitryny.pages.session import (
    HOME,
    adding,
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
_MERGE = frozenset({"owner", "source", "provider", "key", "issued_at"})  # печатка форми злиття (картка 89)
MERGED, BOTH = "merged", "both"  # підсумки злиття на сторінці (`data-code`)
_BINDING = re.compile(r"[A-Za-z0-9_-]{43}")  # рядок cookie, придатний прив'язати `state` входу: як `ids.secret()`
# Підсумок повернення від сервісу чи відключення → слово в `#status` і код відповіді.
_SAID = {
    accounts.TAKEN: ("accounts.taken", 409),
    accounts.REFUSED: ("accounts.refused", 400),
    accounts.LAST: ("accounts.last", 409),
    MERGED: ("merge.done", 200),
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
    for_adding = None if for_agent is not None or for_pages is not None else passkey.form_fields(body, ("adding",))
    if for_adding is not None:
        return _begin_adding(request, provider, for_adding["adding"])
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


def _begin_adding(request: Request, provider: str, sealed: str) -> Response:
    """`POST /signin/СЕРВІС` з полем `adding` (картка 88, сторінка «Sign in to add …»): 303 на authorize іншого
    сервісу; печатка незнайомого акаунта не годиться цьому cookie — сторінка входу `token`; форма з чужого сайту чи
    той самий сервіс — та сама сторінка «Sign in to add …» 400 з реченням про сервіс."""
    binding = request.cookies.get(cookie_name(), "")
    waiting = accounts.pending_of(sealed, binding)
    if waiting is None:
        accounts.failed(provider, "start", "seal")
        return stale(HOME)
    ours = _same_origin(request)
    url = accounts.signin_start(provider, binding, None, None, sealed) if ours else None
    if url is None:
        accounts.failed(provider, "start", "seal" if ours else "origin")
        return adding(waiting.provider, sealed, 400, None, said(provider, False))
    return RedirectResponse(url, status_code=303, headers=frame.HEADERS)


def choose(request: Request, provider: str, how: str, body: bytes) -> Response:
    """`POST /signin/СЕРВІС/new` і `POST /signin/СЕРВІС/add` (картка 88) — кнопки сторінки вибору: форма рівно
    `pending` (печатка незнайомого акаунта цього сервісу й цього cookie браузера, `Origin` — сервер). `new` — нова
    вітрина (`auth/accounts.py: create`), далі як після входу; `add` — сторінка «Sign in to add …». Сервіс не для входу
    — 404 `absence`; форма, `Origin` чи печатка не годяться — сторінка входу `token` («Time’s up. Sign in again.»)."""
    if provider not in accounts.SIGNIN_PROVIDERS or how not in ("new", "add"):
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    fields = passkey.form_fields(body, ("pending",))
    binding = request.cookies.get(cookie_name(), "")
    waiting = None if fields is None else accounts.pending_of(fields["pending"], binding)
    if fields is None or waiting is None or waiting.provider != provider or not _same_origin(request):
        accounts.failed(provider, "choice", "seal")
        return stale(HOME)
    if how == "add":
        return adding(provider, fields["pending"])
    return _attached(accounts.create(fields["pending"], binding), _live(request))


def signin(request: Request, body: bytes) -> Response:
    """`POST /signin` (картка 18): звичайний вхід passkey-ем — `pages/session.py: signed`; вхід зі сторінки «Sign in
    to add …» (картка 88) — `auth/accounts.py: attach` до вітрини ключа, а не вдалося — та сама сторінка 400 з
    кодом для скрипта."""
    entered = passkey.signin(body)
    if isinstance(entered, passkey.Proved):
        binding = request.cookies.get(cookie_name(), "")
        return _attached(accounts.attach(entered.showcase, entered.adding, binding), _live(request))
    if isinstance(entered, passkey.Unsigned) and entered.adding:
        waiting = accounts.pending_of(entered.adding, request.cookies.get(cookie_name(), ""))
        if waiting is None:
            return stale(HOME)
        code = ErrorCode.ABSENCE if entered.missing else ErrorCode.REJECTION
        return adding(waiting.provider, entered.adding, 400, code.value)
    return signed(entered)


def _attached(result: accounts.Attached, live: Id | None) -> Response:
    """Підсумок `create` чи `attach` (картка 88): agent — 303 на адресу програми з кодом (без живої сесії `live`
    разовий рядок браузера знято); сторінки — cookie сесії й 303 на `next`; `Unattached` — сторінка «Sign in to add …»
    400 з реченням; `Declined` — як невдалий вхід через сервіс; печатка вже не годиться — сторінка входу `token`."""
    if isinstance(result, passkey.Created):
        return _unbound(login.issued(result), live)
    if isinstance(result, passkey.Session):
        return signed(result)
    if isinstance(result, accounts.Declined):
        return _declined(result)
    if isinstance(result, accounts.Unattached):
        return _unattached(result)
    return stale(HOME)


def _live(request: Request) -> Id | None:
    """Вітрина живої сесії запиту чи None (тоді після входу agent разовий рядок браузера знімають, `_unbound`)."""
    owner = session(request)
    return None if owner is None else Id("a", owner)


def _unattached(result: accounts.Unattached) -> Response:
    """Сторінка «Sign in to add …» 400 з реченням: невдалий вхід через інший сервіс — `login.said`; інакше —
    `result.said` (`{name}` — `result.named`) чи, без нього, речення про невдалий вхід passkey (`data-code`)."""
    if result.service is not None:
        return adding(result.provider, result.pending, 400, None, said(*result.service))
    if result.said is None:
        return adding(result.provider, result.pending, 400, ErrorCode.REJECTION.value)
    named = WORDS[f"accounts.name_{result.named}"] if result.named else ""
    line = frame.word(result.said, name=named) if result.named else frame.word(result.said)
    return adding(result.provider, result.pending, 400, None, f'<p id="said" role="alert" tabindex="-1">{line}</p>')


def _choice(result: accounts.Unknown) -> HTMLResponse:
    """Сторінка вибору (картка 88): вхід через сервіс з акаунтом, якого ще немає в мережі. Заголовок `choice.title`,
    рядок `choice.line`, головна кнопка `choice.new` (форма `POST /signin/СЕРВІС/new`) і обведена `choice.add` (форма
    `POST /signin/СЕРВІС/add`); обидві форми — поле `pending` з печаткою незнайомого акаунта."""
    name = WORDS[f"accounts.name_{result.provider}"]
    sealed = _attr(result.pending)
    lines = [
        f"<h1>{frame.word('choice.title', name=name)}</h1>",
        f"<p>{frame.word('choice.line', name=name)}</p>",
    ]
    for how, word, look in (("new", "choice.new", "primary"), ("add", "choice.add", "secondary")):
        lines += [
            f'<form method="post" action="/signin/{result.provider}/{how}">',
            f'<input type="hidden" name="pending" value="{sealed}">',
            f'<p><button type="submit" class="{look}">{frame.word(word, name=name)}</button></p>',
            "</form>",
        ]
    main = f'<main data-code="choice" data-provider="{_attr(result.provider)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), headers=frame.HEADERS)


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
    if isinstance(result, accounts.Unknown):
        return _choice(result)  # cookie браузера лишається: до неї прив'язано печатку незнайомого акаунта
    if isinstance(result, accounts.Unattached):
        return _unattached(result)
    if isinstance(result, accounts.Confirmed):
        return delete.confirmed(result)
    if isinstance(result, accounts.Unconfirmed):
        return delete.unconfirmed(number, result) if number is not None else needed(delete.PATH)
    if isinstance(result, accounts.Twin):
        return _twin(number, result) if number is not None else needed(PATH)
    if result == accounts.SIGNED_OUT or number is None:
        return needed(PATH)
    if result == accounts.LINKED:
        return RedirectResponse(Link(PATH).url, status_code=303, headers=frame.HEADERS)
    return _page(number, result)


def _twin(owner: Id, twin: accounts.Twin) -> HTMLResponse:
    """Сторінка злиття (картка 89): що переїде з двійника в цю вітрину, «Merge into this one» і «Cancel»; у обох той
    самий сервіс — `/accounts` 409 `both`; двійник уже не active — як досі, `taken`."""
    shown = merge.preview(owner, twin.source)
    if shown is None:
        return _page(owner, accounts.TAKEN)
    if isinstance(shown, merge.Both):
        return _both(owner, shown)
    name = WORDS[f"accounts.name_{twin.provider}"]
    sealed = seal_payload(
        {"owner": owner.value, "source": twin.source.value, "provider": twin.provider, "key": twin.key}
    ).value
    counts = (
        ("merge.cards", shown.cards),
        ("merge.apps", shown.agents),
        ("merge.subscriptions", shown.subscriptions),
        ("merge.ideas", shown.ideas),
        ("merge.votes", shown.votes),
    )
    lines = [
        f"<h1>{frame.word('merge.title', name=name)}</h1>",
        f"<p>{frame.word('merge.line', name=name)}</p>",
        "<ul>",
        *(f"<li>{frame.word(key, n=str(value))}</li>" for key, value in counts),
        "</ul>",
        f'<form method="post" action="{PATH}/{twin.provider}/merge">',
        f'<input type="hidden" name="merge" value="{_attr(sealed)}">',
        '<p class="actions">',
        f'<button type="submit" class="primary">{frame.word("merge.button")}</button>',
        f'<a class="button secondary" href="{PATH}">{frame.word("merge.cancel")}</a>',
        "</p>",
        "</form>",
    ]
    main = f'<main data-code="merge" data-provider="{_attr(twin.provider)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), headers=frame.HEADERS)


def merge_twin(request: Request, provider: str, body: bytes) -> Response:
    """`POST /accounts/СЕРВІС/merge` (картка 89): злити двійника з печатки у вітрину сесії — `/accounts` з підсумком;
    вхід `token` чи 404 `absence`."""
    if provider not in accounts.PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = session(request)
    fields = passkey.form_fields(body, ("merge",))
    sealed = None if fields is None else unseal_payload(fields["merge"], _MERGE, FORM_LIFETIME)
    if owner is None or sealed is None or sealed["owner"] != owner or sealed["provider"] != provider:
        return stale(PATH)
    source, key = sealed["source"], sealed["key"]
    if not isinstance(source, str) or not isinstance(key, str):
        return stale(PATH)
    try:
        twin = Id("a", source)
    except ValueError:
        return stale(PATH)
    number = Id("a", owner)
    result = merge.merge(number, twin, provider, key)
    if isinstance(result, merge.Both):
        return _both(number, result)
    return _page(number, MERGED if result is not None else accounts.REFUSED)


def _both(owner: Id, both: merge.Both) -> HTMLResponse:
    """`/accounts` 409 `both` (картка 89): «Both have a {Service} account. Disconnect one first.»"""
    line = frame.word("merge.both", name=WORDS[f"accounts.name_{both.provider}"])
    return _page(owner, BOTH, (f"<p>{line}</p>", 409))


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


def _page(owner: Id, result: str | None, line: tuple[str, int] | None = None) -> HTMLResponse:
    """Сторінка; `result` — підсумок повернення від сервісу чи злиття (`data-code` і слово в `#status`); `line` —
    готовий рядок `#status` і код відповіді замість слова з `_SAID` (картка 89: `merge.both` з назвою сервісу)."""
    with db.connect() as conn:
        connected = set(accounts.linked(conn, owner))
    sealed = _attr(seal_payload({"owner": owner.value}).value)
    said = _SAID.get(result) if result is not None else None
    status = f"<p>{frame.word(said[0])}</p>" if said is not None else ""
    if line is not None:
        status, said = line[0], (result or "", line[1])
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
