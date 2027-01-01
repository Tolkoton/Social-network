"""Вхід на сторінки під ключем (`/signin`; картка 18; слова — Docs/page-words.md, «Вхід на сторінки під ключем»).

`GET /signin?next=ШЛЯХ` — сторінка: заголовок «Sign in», рядок «This page is only for you…», порожній рядок стану
`#status` (`role=status`, `tabindex=-1`), над `#actions` — кнопки «Continue with …» ввімкнених сервісів (картка 80,
`pages/login.py: services`, форма `POST /signin/СЕРВІС` з полем `journey` — печатка з `next`, `journey_seal`; картка 82), схований `#actions` з кнопкою «Sign in with a passkey»
(`login.existing`), сховані рядки станів (`<p hidden data-state>`), `noscript` і форма на `POST /signin` з печаткою
`ceremony` (`auth/passkey.py: signin_ceremony`), challenge, rp id і timeout — у `data-` форми (скрипт
`static/signin.js` бере їх при завантаженні, `navigator.credentials.get` — перший await у кліку). `next` — лише наш
шлях (`/` і знаки `Link`, не `//`); інакше `/agents`. Він лежить у печатці, тож POST його не міняє.
Сторінка з cookie сесії, яка вже не жива, — `<main data-code="token">`: скрипт каже «Time’s up. Sign in again.»
(Docs/page-words.md, «Сторінки відмов», `token`), cookie знято.

`POST /signin` — та сама перевірка, що в `/passkey/existing` → сесія kind page (строк — `PAGE_SESSION_MINUTES`
від останньої дії), cookie `__session` на https і `vitryny` на http (local): HttpOnly, Secure на https,
SameSite=Lax, Path=/, без Domain, без строку (сесія браузера; строк тримає сервер), і 303 на `next`. Невідомий passkey — та сама
сторінка 400 з `data-code="absence"` («This passkey no longer works. Try another one.»; скрипт тоді шле
`signalUnknownCredential`), поганий підпис, печатка чи вітрина не active — 400 з `data-code="rejection"` («You
weren’t signed in…»). Обидві — з кнопкою, щоб спробувати ще раз (нова печатка на ту саму адресу повернення).

Вхід через сервіс (картка 80, `pages/accounts.py: begin` і `callback`): добре — `signed` з `passkey.Session` (cookie
сесії й 303 на `next`), ні — `declined` (картка 85): та сама сторінка 400 з `<main data-code="rejection"
data-provider="СЕРВІС">` і реченням про сервіс над кнопками (`pages/login.py: said`: «Sign-in with … was
cancelled.» чи «… didn’t work. Try again, or use another way below.»); кнопки всіх способів входу лишаються, скрипт
речення про passkey на неї не ставить.

`adding(сервіс, печатка, …)` (картка 88) — та сама сторінка для «Sign in to add …»: заголовок `choice.add_title`,
рядок `choice.add_line`, кнопки інших сервісів з полем `adding` і печатка церемонії з `adding` (`auth/passkey.py:
signin_ceremony`); `pages/accounts.py: signin` додає незнайомий акаунт до вітрини ключа.

`stale(path)` — та сама сторінка 400 з `data-code="token"` для дії без живої сесії (картка 19, `POST /agents/off`).

`forget(response)` — та сама відповідь зі знятою cookie (сторінка після видалення вітрини, картка 56).

`session(request)` — номер вітрини живої сесії з cookie (і пересуває `last_seen`) або None. `needed(path)` — 302 на
`/signin?next=ШЛЯХ` для сторінки без сесії.
"""

import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import passkey
from vitryny.auth import session as sessions
from vitryny.auth.flow import LIFETIME, seal_payload, unseal_payload
from vitryny.out.errors import ErrorCode
from vitryny.out.values import Link
from vitryny.pages import frame
from vitryny.pages.login import said, services
from vitryny.pages.words import WORDS

HOME = "/agents"
_NEXT = re.compile(r"/(?!/)[A-Za-z0-9._~/-]{0,200}")
_SCRIPT = (Path(__file__).parent / "static" / "signin.js").read_bytes()
_STATES = ("cancel", "absence", "expired")
# Firebase Hosting перед сервісом (картка 22) пропускає до Cloud Run лише cookie з назвою `__session`.
_SECURE = "__session"
_PLAIN = "vitryny"
_JOURNEY = frozenset({"journey", "issued_at"})


def cookie_name() -> str:
    """Назва cookie сесії: `__session` на https (Secure, Path=/, без Domain — лише свій хост; Firebase Hosting
    пропускає до сервісу лише її, картка 22), `vitryny` на http (local)."""
    return _SECURE if _secure() else _PLAIN


def session(request: Request) -> str | None:
    """Номер вітрини (a-…) живої сесії з cookie запиту; немає, не жива чи вітрина не active — None."""
    secret = request.cookies.get(cookie_name())
    if secret is None:
        return None
    owner = sessions.showcase(secret)
    return None if owner is None else owner.value


def needed(path: str) -> Response:
    """302 на сторінку входу з поверненням на `path` (наш шлях)."""
    return RedirectResponse("/signin?next=" + next_path(path), status_code=302, headers=frame.HEADERS)


def stale(path: str) -> Response:
    """400: сторінка входу з `data-code="token"` і поверненням на `path` — дію без живої сесії чи з печаткою форми,
    що не годиться, не виконано («Time’s up. Sign in again.»)."""
    return _page(next_path(path), ErrorCode.TOKEN.value, 400)


def next_path(value: str | None) -> str:
    """Куди повернути людину після входу: лише наш шлях — `/`, далі знаки `Link`, не `//`; інакше `/agents`."""
    if value is not None and _NEXT.fullmatch(value) is not None:
        return value
    return HOME


def journey_seal(target: str) -> str:
    """Печатка поля `journey` кнопок «Continue with …» сторінки входу (картка 82): шлях `target` і час видачі (діє
    `LIFETIME`); відкритим текстом шлях на сторінку не йде."""
    return seal_payload({"journey": target}).value


def journey_path(value: str) -> str | None:
    """Шлях з печатки `journey`; підпис не той, вигляд не той чи минуло `LIFETIME` — None."""
    payload = unseal_payload(value, _JOURNEY)
    if payload is None or not isinstance(payload["journey"], str):
        return None
    return next_path(payload["journey"])


def page(request: Request) -> Response:
    """200: сторінка входу; cookie сесії, що вже не жива, — з `data-code="token"` і знятою cookie."""
    target = next_path(request.query_params.get("next"))
    stale = request.cookies.get(cookie_name()) is not None and session(request) is None
    response = _page(target, ErrorCode.TOKEN.value if stale else None, 200)
    return forget(response) if stale else response


def signed(entered: passkey.Session | passkey.Unsigned) -> Response:
    """Відповідь на `POST /signin`: 303 на `next` з cookie сесії або сторінка входу 400 з кодом і новою печаткою на
    ту саму адресу повернення (друга спроба веде туди само)."""
    if isinstance(entered, passkey.Session):
        response = RedirectResponse(Link(next_path(entered.next)).url, status_code=303, headers=frame.HEADERS)
        return keep(response, entered.secret)
    code = ErrorCode.ABSENCE if entered.missing else ErrorCode.REJECTION
    return _page(next_path(entered.next or None), code.value, 400)


def declined(target: str, provider: str, cancelled: bool) -> Response:
    """400: сторінка входу після невдалого входу через сервіс `provider` (картка 85) з реченням про нього і новою
    печаткою на `target`."""
    return _page(next_path(target or None), ErrorCode.REJECTION.value, 400, (provider, cancelled))


def adding(provider: str, sealed: str, status: int = 200, code: str | None = None, sentence: str = "") -> Response:
    """Сторінка «Sign in to add {сервіс}» (картка 88): ті самі способи входу, що на `/signin` (passkey і кнопки інших
    сервісів з полем `adding`), печатка незнайомого акаунта `sealed` — у печатці церемонії passkey і в полі `adding`.
    `code` — `data-code` (скрипт скаже свій рядок), `sentence` — готовий HTML речення над кнопками (`role=alert`)."""
    return _page(HOME, code, status, None, (provider, sealed, sentence))


def keep(response: Response, value: str) -> Response:
    """Поставити cookie сесії `value` на відповідь (HttpOnly, Secure на https, SameSite=Lax, Path=/, без строку):
    рядок сесії після входу чи, для входу через сервіс (картка 80), разовий рядок браузера до повернення."""
    response.set_cookie(cookie_name(), value, path="/", secure=_secure(), httponly=True, samesite="lax")
    return response


def forget(response: Response) -> Response:
    """Зняти cookie сесії з відповіді (вітрину видалено, картка 56, чи сесія вже не жива)."""
    response.delete_cookie(cookie_name(), path="/", secure=_secure(), httponly=True, samesite="lax")
    return response


def script() -> Response:
    """`/static/signin.js` сторінки входу під ключем."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _page(
    target: str,
    code: str | None,
    status: int,
    service: tuple[str, bool] | None = None,
    add: tuple[str, str, str] | None = None,
) -> HTMLResponse:
    """Сторінка входу з новою печаткою на `target`; `code` — у `data-code` (скрипт скаже свій рядок); `service` —
    сервіс і чи людина скасувала (картка 85): речення `said` над кнопками й `data-provider`, рядка скрипта немає.
    `add` (картка 88) — сервіс незнайомого акаунта, його печатка й готове речення: заголовок `choice.add_title`,
    рядок `choice.add_line`, кнопки інших сервісів з полем `adding`, печатка церемонії з `adding`."""
    if add is None:
        ceremony = passkey.signin_ceremony(target)
        title, line = frame.word("signin.title"), frame.word("signin.line")
        buttons, sentence = services("journey", journey_seal(target)), []
    else:
        provider, sealed, shown = add
        name = WORDS[f"accounts.name_{provider}"]
        ceremony = passkey.signin_ceremony(target, sealed)
        title, line = frame.word("choice.add_title", name=name), frame.word("choice.add_line", name=name)
        buttons, sentence = services("adding", sealed, provider), [shown] if shown else []
    lines = [
        f"<h1>{title}</h1>",
        f"<p>{line}</p>",
        '<p id="status" role="status" tabindex="-1"></p>',
        *([said(*service)] if service is not None else []),
        *sentence,
        *buttons,
        '<div id="actions" hidden>',
        f'<p><button type="button" id="signin" class="primary">{frame.word("login.existing")}</button></p>',
        "</div>",
        *(f'<p hidden data-state="{state}">{frame.word("signin." + state)}</p>' for state in _STATES),
        f'<p hidden data-state="unsupported">{frame.word("login.noscript")}</p>',
        f"<noscript><p>{frame.word('login.noscript')}</p></noscript>",
        (
            f'<form id="signin-form" method="post" action="/signin" data-lifetime="{LIFETIME}"'
            f' data-challenge="{escape(ceremony.challenge, quote=True)}"'
            f' data-rp-id="{escape(ceremony.rp_id, quote=True)}" data-timeout="{ceremony.timeout}">'
        ),
        f'<input type="hidden" name="ceremony" value="{escape(ceremony.sealed, quote=True)}">',
        '<input type="hidden" name="credential" value="">',
        "</form>",
        '<script src="/static/signin.js"></script>',
    ]
    main = "<main>" if code is None else f'<main data-code="{escape(code, quote=True)}"{_provider(service)}>'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=frame.HEADERS)


def _provider(service: tuple[str, bool] | None) -> str:
    """Атрибут `data-provider` для `<main>` після невдалого входу через сервіс; інакше порожньо."""
    return "" if service is None else f' data-provider="{escape(service[0], quote=True)}"'



def _secure() -> bool:
    return urlsplit(Link("").url).scheme == "https"
