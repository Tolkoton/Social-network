"""Сторінка чату `/chat/r-…` (картка 53; Docs/architecture.md, «Що відкриває token, а що passkey»; слова —
Docs/page-words.md, «Чат», з канви 2026-12-27): двоє, які погодились на знайомство, пишуть одне одному; їхні agents
цих слів не бачать (`meet/chat.py`).

`GET /chat/r-НОМЕР`: не номер r- — 404 `absence`. Без живої сесії passkey — 302 на `/signin?next=/chat/r-НОМЕР`
(`pages/session.py: needed`), у тілі жодного слова. Запиту немає — 404 `absence`; вітрина сесії не одна з двох сторін
— 403 `ownership`; запит не `accepted`, `confirmed` чи `closed` (`meet/chat.py: OPEN`, картка 54) — 400 `state` (сторінки відмов `frame.refusal`). Інакше — 200, `frame.HEADERS`
(`Cache-Control: no-store`; `X-Robots-Tag: noindex` ставить `web/app.py`): заголовок «Chat» (`id="chat-title"`),
список `role=log` з `aria-labelledby` на нього — повідомлення від старших до новіших: підпис «You» чи «The other
person» (19 px жирним; свої — на тлі #e8effd, чужі — #f3f2f1), дата й час сервера (UTC), текст через `human.read`
(замок 3), екранований, переноси — `<br>`, `dir="auto"` (мова людини невідома й не потрібна). Стертий текст
(`Unreadable`) не показується. Порожній — «No messages yet.». Унизу — форма: рядок стану `#status` (помилки — над
полем), схований блок `#again` з кнопкою «Sign in with a passkey», видимий підпис «Your message», багаторядкове поле
`text` (Enter — новий рядок, без `enterkeyhint` і placeholder), під ним «Up to {n} characters.» і одна кнопка «Send».
Поле `form` — печатка `SIGNING_KEY` з номером вітрини сесії й запитом (`auth/flow.py: seal_payload`, діє
`FORM_LIFETIME`, як у картці 19; проти чужих сайтів).

`POST /chat/r-НОМЕР` — форма рівно `form` і `text` (`application/x-www-form-urlencoded`). Не номер r- — 404
`absence`; без живої сесії, з печаткою, що не годиться, чи з іншими полями — сторінка входу `data-code="token"`
(`session.stale`, повернення на цей чат); далі ті самі перевірки сторони й стану. Текст лише з пробілів — нічого не
збережено, 303 назад. Інакше `meet/chat.py: post` (`human.put_text`, призначення `words`, межа — `ARMOR_MAX_CHARS`):
задовге — та сама сторінка 400 з `data-code="length"` і рядком «Message must be up to {n} characters…» над полем;
Model Armor не пропустив — 400 `rejection` («This message didn’t pass the check…»), повідомлення немає; збій Google —
сторінка відмови 500 `fault`; пройшло — 303 на сторінку чату. Сторінка тексту не повторює: поле після відмови без
скрипту порожнє; скрипт `static/chat.js` шле форму сам, текст у полі лишається, а коли вхід минув, показує «Time’s
up. Sign in again.» і кнопку входу в самому чаті й після входу надсилає те саме (WCAG 2.2.5).
"""

from datetime import UTC, datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl

import psycopg
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from vitryny.auth.flow import seal_payload, unseal_payload
from vitryny.human.read import Unreadable, read
from vitryny.human.storage import StorageFailed
from vitryny.meet import chat
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Id, Link
from vitryny.pages import frame
from vitryny.pages.agents import FORM_LIFETIME, day
from vitryny.pages.session import needed, session, stale
from vitryny.settings.start import ARMOR_MAX_CHARS
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

PATH = "/chat/"
# Скільки байтів може мати тіло форми: знак UTF-8 — до 4 байтів, кожен у формі — `%XX`; і поле печатки.
FORM_MAX = ARMOR_MAX_CHARS * 12 + 4096
_FIELDS = ("form", "text")
_FORM = frozenset({"owner", "request", "issued_at"})
_SCRIPT = (Path(__file__).parent / "static" / "chat.js").read_bytes()
# Код підсумку форми → слово над полем.
_SAID = {ErrorCode.LENGTH.value: "chat.length", ErrorCode.REJECTION.value: "chat.rejection"}
# Рядки станів для скрипту: помилки форми й вхід у самому чаті.
_STATES = (
    *_SAID.items(),
    ("expired", "signin.expired"),
    ("cancel", "signin.cancel"),
    ("unsupported", "login.noscript"),
)
_REFUSALS = {
    ErrorCode.ABSENCE: ("absence", 404),
    ErrorCode.OWNERSHIP: ("ownership", 403),
    ErrorCode.STATE: ("state", 400),
}


def page(request: Request, value: str) -> Response:
    """`GET /chat/r-НОМЕР`: 404 `absence`, 302 на вхід без сесії, відмова сторони чи стану або сторінка чату."""
    number = chat.number(value)
    if number is None:
        return _refused(Refusal(ErrorCode.ABSENCE))
    owner = session(request)
    if owner is None:
        return needed(PATH + number.value)
    with db.connect() as conn, db.transaction(conn) as tx:
        refused = chat.opened(tx, owner, number)
        if refused is not None:
            return _refused(refused)
        return _render(tx, number, owner, None)


async def post(request: Request, value: str, body: bytes) -> Response:
    """`POST /chat/r-НОМЕР`: повідомлення вітрини сесії; 303 на чат, та сама сторінка з кодом чи відмова."""
    number = chat.number(value)
    if number is None:
        return _refused(Refusal(ErrorCode.ABSENCE))
    owner = await run_in_threadpool(session, request)
    if owner is None:
        return stale(PATH + number.value)
    if len(body) > FORM_MAX:
        return await run_in_threadpool(_answer, number, owner, ErrorCode.LENGTH.value)
    fields = _fields(body)
    if fields is None:
        return stale(PATH + number.value)
    sealed = unseal_payload(fields["form"], _FORM, FORM_LIFETIME)
    if sealed is None or sealed["owner"] != owner or sealed["request"] != number.value:
        return stale(PATH + number.value)
    return await run_in_threadpool(_post, number, owner, fields["text"].replace("\r\n", "\n"))


def script() -> Response:
    """`/static/chat.js` сторінки чату."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _fields(body: bytes) -> dict[str, str] | None:
    """Поля `form` і `text` форми (кожне раз, UTF-8 у `%XX`); інше, повтор, не ASCII чи не UTF-8 — None."""
    try:
        pairs = parse_qsl(
            body.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=len(_FIELDS),
            encoding="utf-8",
            errors="strict",
        )
    except (UnicodeDecodeError, ValueError):
        return None
    fields = dict(pairs)
    if len(pairs) != len(_FIELDS) or set(fields) != set(_FIELDS):
        return None
    return fields


def _post(number: Id, owner: str, text: str) -> Response:
    back = RedirectResponse(Link(PATH + number.value).url, status_code=303, headers=frame.HEADERS)
    with db.connect() as conn:
        with db.transaction(conn) as tx:
            refused = chat.opened(tx, owner, number)
            if refused is not None:
                return _refused(refused)
            if not text.strip():
                return back
            # Відмова `rejection` фіксує транзакцію: рядок human_text і text.screened лишаються (`meet/chat.py`).
            result = chat.post(tx, Id("a", owner), number, text)
        if not isinstance(result, Refusal):
            return back
        if result.code not in _SAID:
            return frame.refusal(ErrorCode.FAULT.value, "fault", 500)
        with db.transaction(conn) as tx:
            return _render(tx, number, owner, result.code.value)


def _answer(number: Id, owner: str, code: str) -> Response:
    with db.connect() as conn, db.transaction(conn) as tx:
        refused = chat.opened(tx, owner, number)
        if refused is not None:
            return _refused(refused)
        return _render(tx, number, owner, code)


def _refused(refused: Refusal) -> HTMLResponse:
    """Сторінка відмови сторони чи стану (`absence` 404, `ownership` 403, `state` 400)."""
    key, status = _REFUSALS[refused.code]
    return frame.refusal(refused.code.value, key, status)


def _render(tx: Connection, number: Id, owner: str, code: str | None) -> HTMLResponse:
    """Сторінка чату; `code` — підсумок форми (у `data-code` і словом над полем)."""
    lines = ['<h1 id="chat-title">' + frame.word("chat.title") + "</h1>"]
    lines.append('<div class="chat" role="log" aria-labelledby="chat-title">')
    shown = 0
    for message in chat.messages(tx, number):
        try:
            text = read(tx, message.words)
        except Unreadable:
            continue
        except StorageFailed:
            return frame.refusal(ErrorCode.FAULT.value, "fault", 500)
        lines += _message(message, text, message.showcase == owner)
        shown += 1
    if shown == 0:
        lines.append(f"<p>{frame.word('chat.empty')}</p>")
    lines.append("</div>")
    lines += _form(number, owner, code)
    main = "<main>" if code is None else f'<main data-code="{escape(code, quote=True)}">'
    status = 200 if code is None else 400
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=frame.HEADERS)


def _message(message: chat.Message, text: str, mine: bool) -> list[str]:
    """Повідомлення: чиє, коли (UTC) і текст, екранований, з переносами `<br>`."""
    at = message.at.astimezone(UTC)
    words = "<br>\n".join(escape(part, quote=False) for part in text.replace("\r\n", "\n").split("\n"))
    return [
        f'<div class="message {"mine" if mine else "theirs"}">',
        f'<p class="who">{frame.word("chat.you" if mine else "chat.them")}</p>',
        f'<p class="when"><time datetime="{_iso(at)}">{escape(day(at), quote=False)}, {at:%H:%M} UTC</time></p>',
        f'<p class="words" dir="auto">{words}</p>',
        "</div>",
    ]


def _iso(at: datetime) -> str:
    return at.replace(microsecond=0).isoformat()


def _form(number: Id, owner: str, code: str | None) -> list[str]:
    """Форма внизу: рядок стану зі словом підсумку `code`, вхід у самому чаті, поле й кнопка «Send»."""
    n = f"{ARMOR_MAX_CHARS:,}"
    said = _SAID.get(code) if code is not None else None
    toned = "" if said is None else ' data-tone="bad"'
    shown = "" if said is None else frame.word(said, n=n)
    sealed = escape(seal_payload({"owner": owner, "request": number.value}).value, quote=True)
    action = escape(PATH + number.value, quote=True)
    return [
        f'<form id="chat-form" method="post" action="{action}">',
        f'<input type="hidden" name="form" value="{sealed}">',
        f'<p id="status" role="status" tabindex="-1"{toned}>{shown}</p>',
        '<div id="again" hidden>',
        f'<p><button type="button" id="signin" class="primary">{frame.word("login.existing")}</button></p>',
        "</div>",
        f'<label for="text">{frame.word("chat.label")}</label>',
        '<textarea id="text" name="text" rows="6" required aria-describedby="text-hint status"></textarea>',
        f'<p id="text-hint" class="under">{frame.word("chat.hint", n=n)}</p>',
        f'<p><button type="submit" class="primary" id="send">{frame.word("chat.send")}</button></p>',
        "</form>",
        *(f'<p hidden data-state="{state}">{frame.word(key, n=n)}</p>' for state, key in _STATES),
        '<script src="/static/chat.js"></script>',
    ]
