"""Сторінка «Remove yourself from Connect by Interests?» (`/showcase/delete`; картка 56; слова — Docs/page-words.md,
«Видалити мене з Мережі вітрин», з канви 2026-12-27; Docs/architecture.md, «Що відкриває token, а що passkey»:
видалити вітрину — лише свіжим passkey, самої cookie сесії не досить).

`GET /showcase/delete` без живої сесії — 302 на `/signin?next=/showcase/delete`. Із сесією — 200, `frame.HEADERS`:
заголовок `delete.title`, рядок стану `#status`, список `<ul>` — `delete.pois` (вітрин, що зникнуть: та, що в
сесії, — 1), `delete.cards` (її картки, що стануть `deleted`: усі, крім знятих оператором) і `delete.apps` (рахунок
той самий, що рядки «Your apps», `auth/session.py: apps`, з Muse через код); речення `delete.sentence` і
`delete.copies` (відкритий сайт, картка 65). Форма на `POST /showcase/delete`: поле `form` — печатка `SIGNING_KEY` з
номером вітрини сесії й позначкою `confirm` (`auth/flow.py: seal_payload`, діє `FORM_LIFETIME`, як у картці 19;
проти чужих сайтів), поле `confirm` = `delete`, порожні `ceremony` і `credential`; `data-allow` — id ключів вітрини
(`allowCredentials`: ключ іншого учасника телефон не запропонує, а сервер відкине). Під нею — червона кнопка
`delete.button` (`.danger`, схована, поки скрипт не готовий) і обведена `delete.back` (`.secondary`, того самого
розміру) — посилання на «Your apps». Скрипт `static/delete.js` при завантаженні бере параметри свіжого входу з
`POST /showcase/delete/options`, а клік «Delete forever» — `navigator.credentials.get` з `allowCredentials` і шле
форму.

`POST /showcase/delete/options` — форма рівно `form`: без живої сесії чи з печаткою, що не годиться, — 400 JSON
`token`; інакше `auth/passkey.py: delete_ceremony` — challenge, rp id, timeout і печатка `ceremony`.

`POST /showcase/delete` — форма рівно `form`, `confirm`, `ceremony`, `credential`. Без живої сесії, з печаткою, що не
годиться, з `confirm` не `delete` чи з іншими полями — сторінка входу з `data-code="token"` і поверненням сюди
(`session.stale`), нічого не змінено. Ключа немає — та сама сторінка 400 з `data-code="absence"`
(`signin.absence`; скрипт шле `signalUnknownCredential`); поганий підпис, печатка, ключ іншої вітрини —
400 `rejection` (`signin.cancel`). Інакше `auth/delete.py: delete_showcase`: збій Google — сторінка відмови 500
`fault` (у базі нічого не змінено, можна повторити), вітрина вже не active — 400 `state`; вийшло — 200, cookie
сесії знято, `delete.done` і `delete.done_line` (показується завжди), а `<main data-gone>` несе id ключів, які щойно
стерто: скрипт для кожного кличе `PublicKeyCredential.signalUnknownCredential`, якщо метод є. `delete.done_line`
(про ключ на пристрої) — лише коли ключі були (картка 87: у вітрини без passkey цього речення немає).

Вітрина без жодного passkey (картка 87; власник 2027-01-01: «Вхід Google аккаунтом додай.»; вхід через сервіс,
картки 80 і 84): замість форми passkey — на кожен сервіс `auth/accounts.py: confirmable` (сервіс входу, підключений і
ввімкнений) форма `POST /showcase/delete/СЕРВІС` з тими самими `form` і `confirm` і червоною кнопкою
`delete.confirm_СЕРВІС` («Confirm with Google»…); скрипту немає. Сервісу такого немає (програму в сервісі вимкнено) —
сторінка як для passkey. `POST /showcase/delete/СЕРВІС` — форма рівно `form` і `confirm`: сервіс не з
`SIGNIN_PROVIDERS` — 404 `absence`; без сесії, з печаткою, що не годиться, чи `confirm` не `delete` — `session.stale`;
`auth/accounts.py: delete_start` — 303 на authorize сервісу, а None (у вітрини вже є passkey, сервіс не
підключено чи вимкнено) — 303 назад на `/showcase/delete`. Повернення — `/accounts/СЕРВІС/callback`
(`pages/accounts.py`): `Confirmed` — `confirmed` (видалення, як після passkey), `Unconfirmed` — `unconfirmed`:
та сама сторінка 400 `data-code="rejection"` з реченням `login.service_cancelled` чи `login.service_failed` під
`#status` (`pages/login.py: said`, як на сторінці входу), нічого не стерто.
"""

from html import escape
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth import accounts, passkey
from vitryny.auth import session as sessions
from vitryny.auth.delete import delete_showcase
from vitryny.auth.flow import LIFETIME, seal_payload, unseal_payload
from vitryny.out.encode import json_response
from vitryny.out.errors import ErrorCode, Refusal, refusal_record
from vitryny.out.values import Host, Id, Link
from vitryny.pages import frame
from vitryny.pages.agents import FORM_LIFETIME
from vitryny.pages.login import said
from vitryny.pages.session import HOME, cookie_name, forget, needed, session, stale
from vitryny.store import db

PATH = "/showcase/delete"
CONFIRM = "delete"  # позначка підтвердження: поле `confirm` і та сама в печатці `form`
_FORM = frozenset({"owner", "confirm", "issued_at"})
_FIELDS = ("form", "confirm", "ceremony", "credential")
_SCRIPT = (Path(__file__).parent / "static" / "delete.js").read_bytes()
_STATES = (("cancel", "signin.cancel"), ("absence", "signin.absence"), ("expired", "signin.expired"))
_SHOWCASES = 1  # вітрина сесії: одна людина — один ключ — одна вітрина
_REMOVED = ("removed", "deleted")  # картки, що не зміняться: зняті оператором чи вже стерті


def page(request: Request) -> Response:
    """`GET /showcase/delete`: без сесії — 302 на вхід; із сесією — сторінка підтвердження."""
    owner = session(request)
    if owner is None:
        return needed(PATH)
    return _page(Id("a", owner), None, 200)


def options(request: Request, body: bytes) -> Response:
    """`POST /showcase/delete/options`: параметри свіжого входу або 400 `token`."""
    owner = session(request)
    fields = passkey.form_fields(body, ("form",))
    if owner is None or fields is None or not _sealed(fields["form"], owner):
        return json_response(refusal_record(Refusal(ErrorCode.TOKEN)), 400)
    return json_response(passkey.delete_options(passkey.delete_ceremony(Id("a", owner))))


def delete(request: Request, body: bytes) -> Response:
    """`POST /showcase/delete`: свіжий ключ вітрини сесії → видалення; інакше вхід, сторінка з кодом чи відмова."""
    owner = session(request)
    fields = passkey.form_fields(body, _FIELDS)
    if owner is None or fields is None or fields["confirm"] != CONFIRM or not _sealed(fields["form"], owner):
        return stale(PATH)
    number = Id("a", owner)
    signed = passkey.delete_signed(number, fields["ceremony"], fields["credential"])
    if isinstance(signed, passkey.Missing):
        return _page(number, ErrorCode.ABSENCE.value, 400)
    if signed is None:
        return _page(number, ErrorCode.REJECTION.value, 400)
    return _erase(number)


def _erase(number: Id) -> Response:
    """`auth/delete.py: delete_showcase` і екран після видалення з знятою cookie сесії, чи сторінка відмови."""
    gone = sessions.keys(number).ids
    with db.connect() as conn:
        result = delete_showcase(conn, number)
    # Скільки чого стерто — у події `showcase.deleted`; людині — лише що її видалено.
    if isinstance(result, Refusal):
        if result.code == ErrorCode.STATE:
            return frame.refusal(ErrorCode.STATE.value, "state")
        return frame.refusal(ErrorCode.FAULT.value, "fault", 500)
    return forget(_done(gone))


def confirm(request: Request, provider: str, body: bytes) -> Response:
    """`POST /showcase/delete/СЕРВІС` (картка 87): 303 на authorize сервісу чи назад на сторінку, вхід `token` чи
    404 `absence`."""
    if provider not in accounts.SIGNIN_PROVIDERS:
        return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
    owner = session(request)
    fields = passkey.form_fields(body, ("form", "confirm"))
    if owner is None or fields is None or fields["confirm"] != CONFIRM or not _sealed(fields["form"], owner):
        return stale(PATH)
    target = accounts.delete_start(Id("a", owner), request.cookies.get(cookie_name(), ""), provider)
    return RedirectResponse(target or Link(PATH).url, status_code=303, headers=frame.HEADERS)


def confirmed(result: accounts.Confirmed) -> Response:
    """Видалення підтверджено через сервіс (картка 87): те саме, що після свіжого passkey."""
    return _erase(result.owner)


def unconfirmed(owner: Id, result: accounts.Unconfirmed) -> Response:
    """Підтвердження через сервіс не вдалося (картка 87): сторінка 400 з реченням про сервіс, нічого не стерто."""
    return _page(owner, ErrorCode.REJECTION.value, 400, (result.provider, result.cancelled))


def script() -> Response:
    """`/static/delete.js` сторінки видалення."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _sealed(value: str, owner: str) -> bool:
    """Печатка `form` цієї вітрини з позначкою підтвердження, не старша за `FORM_LIFETIME`."""
    sealed = unseal_payload(value, _FORM, FORM_LIFETIME)
    return sealed is not None and sealed["owner"] == owner and sealed["confirm"] == CONFIRM


def _cards(owner: Id) -> int:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT count(*) FROM card WHERE showcase = %s AND state <> ALL(%s)", (owner.value, list(_REMOVED))
        ).fetchone()
    return int(str(row[0])) if row is not None else 0


def _page(owner: Id, code: str | None, status: int, service: tuple[str, bool] | None = None) -> HTMLResponse:
    """Сторінка підтвердження; `code` — у `data-code` (скрипт скаже свій рядок); `service` — сервіс і чи людина
    скасувала, коли підтвердження через нього не вдалося (картка 87; речення `pages/login.py: said` під `#status`)."""
    sealed = _attr(seal_payload({"owner": owner.value, "confirm": CONFIRM}).value)
    keys = sessions.keys(owner).ids
    providers = [] if keys else accounts.confirmable(owner)
    head = [
        f"<h1>{frame.word('delete.title')}</h1>",
        '<p id="status" role="status" tabindex="-1"></p>',
        *([said(*service)] if service is not None else []),
        "<ul>",
        f"<li>{frame.word('delete.pois', n=str(_SHOWCASES))}</li>",
        f"<li>{frame.word('delete.cards', n=str(_cards(owner)))}</li>",
        f"<li>{frame.word('delete.apps', n=str(len(sessions.apps(owner))))}</li>",
        "</ul>",
        f"<p>{frame.word('delete.sentence')}</p>",
        f"<p>{frame.word('delete.copies')}</p>",
    ]
    back = f'<a class="button secondary" href="{HOME}">{frame.word("delete.back")}</a>'
    if providers:
        lines = head + [line for provider in providers for line in _service(provider, sealed)]
        lines.append(f'<p class="actions">{back}</p>')
    else:
        lines = head + _passkey(_attr(" ".join(keys)), sealed, back)
    main = "<main>" if code is None else f'<main data-code="{_attr(code)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=frame.HEADERS)


def _passkey(allow: str, sealed: str, back: str) -> list[str]:
    """Форма свіжого passkey (картка 56): `data-allow` — ключі вітрини; червона кнопка, поки скрипт не готовий, схована."""
    return [
        (
            f'<form id="delete-form" method="post" action="{PATH}" data-lifetime="{LIFETIME}"'
            f' data-allow="{allow}">'
        ),
        f'<input type="hidden" name="form" value="{sealed}">',
        f'<input type="hidden" name="confirm" value="{CONFIRM}">',
        '<input type="hidden" name="ceremony" value="">',
        '<input type="hidden" name="credential" value="">',
        '<p class="actions">',
        f'<button type="button" id="delete" class="danger" hidden>{frame.word("delete.button")}</button>',
        back,
        "</p>",
        "</form>",
        f'<p class="alone" id="again" hidden><a href="/signin?next={PATH}">{frame.word("login.existing")}</a></p>',
        *(f'<p hidden data-state="{state}">{frame.word(key)}</p>' for state, key in _STATES),
        f'<p hidden data-state="unsupported">{frame.word("login.noscript")}</p>',
        f"<noscript><p>{frame.word('login.noscript')}</p></noscript>",
        '<script src="/static/delete.js"></script>',
    ]


def _service(provider: str, sealed: str) -> list[str]:
    """Форма підтвердження через сервіс (картка 87): `form`, `confirm` і червона кнопка «Confirm with …»."""
    return [
        f'<form method="post" action="{PATH}/{provider}">',
        f'<input type="hidden" name="form" value="{sealed}">',
        f'<input type="hidden" name="confirm" value="{CONFIRM}">',
        f'<p><button type="submit" class="danger">{frame.word(f"delete.confirm_{provider}")}</button></p>',
        "</form>",
    ]


def _done(gone: tuple[str, ...]) -> HTMLResponse:
    """Екран після видалення; `data-gone` — стерті ключі для `signalUnknownCredential`; ключів не було (картка
    87) — без речення про ключ на пристрої."""
    lines = [f"<h1>{frame.word('delete.done')}</h1>"]
    if gone:
        lines.append(f"<p>{frame.word('delete.done_line')}</p>")
    lines.append('<script src="/static/delete.js"></script>')
    main = f'<main data-gone="{_attr(" ".join(gone))}" data-rp-id="{_attr(Host().name)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=200, headers=frame.HEADERS)


def _attr(value: str) -> str:
    return escape(value, quote=True)
