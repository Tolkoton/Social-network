"""Сторінка оригіналу картки `/v/РЯДОК` (картка 40; Docs/architecture.md, «Як людина бачить чужі малюнки»; Docs/flow.md,
«Пошук: від кодів до переказу») з малюнками картки (картка 44; Docs/flow.md, «Малюнок»).

Посилання дає tool `view_link` (`cards/view.py: link`). `GET /v/РЯДОК`: рядок не того виду, token kind `view` немає
чи картка вже не `active` — 404, сторінка відмови `absence` («This page no longer exists»; `frame.refusal`). Інакше
без живої сесії passkey — 302 на `/signin?next=/v/РЯДОК` (`pages/session.py: needed`), у тілі жодного слова картки.
Із сесією будь-якої вітрини — 200, `HEADERS` (`frame.HEADERS` і `img-src blob:` для показу вибраного фото;
`Cache-Control: no-store`; `X-Robots-Tag: noindex` ставить `web/app.py`): заголовок — назва виду (`vocab.label`);
текст картки — `human/member.py: member_text` → `frame.member` (елемент `data-member-text` з `lang` = мова картки,
мовою автора, без перекладу); тоді підписи з `pages/words.py` (`card.*` — слова сайту з картки 65): Point of interest
(c-…), Member (a-…), Kind, Written in (назва мови тексту), Speaks (назви мов), Country (коли є), Open until (дата
словами, UTC). Назви — з `vocab`, усе екрановано. Текст, який уже не читається (`Unreadable`), — та сама відмова 404.

Малюнки (картка 44): коли в картки є `accepted` (`human/read.py: images`) — «Pictures» і `<img src="/v/РЯДОК/h-…">`
кожного. `GET /v/РЯДОК/h-…` (`picture`) — байти з оригіналів (`human/read.py: read_image`) лише під сесією passkey
(без неї — 302 на вхід), лише малюнок цієї картки (інакше 404 `absence`), з типом формату, `Cache-Control: no-store`,
`X-Robots-Tag: noindex` і `X-Content-Type-Options: nosniff`.

Власник картки (вітрина сесії = вітрина картки) бачить форму «Add a picture» (слова `picture.*`; Docs/page-words.md,
«Додати малюнок»): підказка «A photo or picture, up to 4 MB.» над кнопкою, рядок стану `#status`, одна кнопка
«Choose a picture» — `<label>` на вигляд кнопки над `input type=file` (схований оком, не `display:none`: до нього
дістається клавіатура), `accept` JPEG, PNG, BMP (JPEG першим), без `capture`. Після вибору (`static/picture.js`) —
вибране фото, головна «Send» і `.link` «Choose another»; фото, більше за межу, скрипт сам зменшує (canvas → JPEG);
поки йде надсилання, кнопка неактивна. «Send» є і без JavaScript. Форма `POST /v/РЯДОК` (`multipart/form-data`) з
полями `form` — печатка `SIGNING_KEY` з номером вітрини сесії й карткою (`auth/flow.py: seal_payload`, діє
`FORM_LIFETIME`, як у картці 19; проти чужих сайтів) — і `picture`.

`add` — `POST /v/РЯДОК`: картка вже не відкривається — 404 `absence`; без живої сесії чи з печаткою, що не годиться,
— сторінка входу `data-code="token"` (`session.stale`); чужа картка — 403 `ownership`. Тіло, довше за межу й
`FORM_OVERHEAD`, — `size` без читання форми; порожній файл — `empty`; інакше `human/image.py: put_image` (via — None,
сторінка). Відповідь — та сама сторінка з `<main data-code="КОД">` і словом підсумку в `#status`: 200 `accepted`
(«Picture received…»), 400 `format`, `size`, `empty`, `rejection`, 500 `fault` («Couldn’t send…»). Скрипт шле форму
сам (`fetch`) і бере код з відповіді; без скрипту людина бачить ту саму сторінку.

Дані картки для віконця MCP Apps (картка 57; `mcp/apps.py`) — `/v/РЯДОК/data`. Це сторінка для людей: `out` її не
складає, tools її не віддають. Рядок не того виду, token немає чи картка не `active` — 404 `absence`. `GET` — лише з
cookie живої сесії passkey (будь-якої вітрини); `POST` — форма рівно `ceremony` і `credential`
(`auth/passkey.py: view_signed`: печатка `POST /v/РЯДОК/data/options` того самого рядка і
`verify_authentication_response` ключа будь-якої активної вітрини). Без них — 401 JSON `token`; ключа, якого сервер
не знає, — 401 `absence`. Відповідь 200 — JSON для людини: `card` (c-…), `member` (a-…), `kind` (наша назва з
`vocab`, `kinds.toml`), `written_in` (назва мови тексту), `speaks` (назви мов), `country` (назва чи null),
`open_until` (дата словами, UTC), `member_text` — `{"text", "lang", "author"}` (`human/member.py: member_text`, текст
через `human.read` з його `lang`) і `pictures` — `[{"type", "data"}]`, байти `human.read_image` у base64. Заголовки —
`Cache-Control: no-store`, `X-Robots-Tag: noindex`, `X-Content-Type-Options: nosniff`; на `POST` (і відмову
`POST`) — ще `Access-Control-Allow-Origin: *` без `Allow-Credentials`: віконце хоста шле форму без cookie, а форма
urlencoded не просить preflight. Текст, що вже не читається, — 404 `absence`.

`POST /v/РЯДОК/data/options` — порожня форма: параметри `navigator.credentials.get` (`auth/passkey.py:
view_ceremony`, `delete_options`) — challenge, timeout, rp id (хост BASE_URL), user verification і печатка
`ceremony`; ті самі 404 і CORS; будь-яке поле — 400 `field`.
"""

import base64
import json
from datetime import UTC
from html import escape
from pathlib import Path

import psycopg
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.types import Message

from vitryny import vocab
from vitryny.auth import passkey
from vitryny.auth.flow import seal_payload, unseal_payload
from vitryny.cards import view
from vitryny.human import image, member
from vitryny.human.put import ACCEPTED
from vitryny.human.read import Unreadable, images, read_image
from vitryny.out.encode import json_response
from vitryny.out.errors import ErrorCode, Refusal, refusal_record
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Id
from vitryny.pages import frame
from vitryny.pages.agents import FORM_LIFETIME, day
from vitryny.pages.session import needed, session, stale
from vitryny.settings.start import ARMOR_MAX_IMAGE_BYTES, ARMOR_MAX_IMAGE_MB
from vitryny.store import db

# Скільки байтів понад межу малюнка може мати тіло форми: межі multipart, назви полів і печатка.
FORM_OVERHEAD = 65_536
HEADERS = {
    **frame.HEADERS,
    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'",
}
PICTURE_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex"}
DATA_HEADERS = PICTURE_HEADERS
# Віконце хоста (картка 57) шле POST з іншого origin без cookie: відповідь дозволено читати будь-кому, без credentials.
_CORS = {"Access-Control-Allow-Origin": "*"}
_CREDENTIAL = ("ceremony", "credential")
_FORM = frozenset({"owner", "card", "issued_at"})
_SCRIPT = (Path(__file__).parent / "static" / "picture.js").read_bytes()
EMPTY = "empty"
# Код підсумку форми → слово `picture.*` і тон рядка стану.
_SAID = {
    ACCEPTED: ("picture.received", None),
    ErrorCode.FORMAT.value: ("picture.format", "bad"),
    ErrorCode.SIZE.value: ("picture.size", "bad"),
    EMPTY: ("picture.empty", "bad"),
    ErrorCode.REJECTION.value: ("picture.rejection", "bad"),
    ErrorCode.FAULT.value: ("picture.failed", "bad"),
}
_STATUS = {ACCEPTED: 200, ErrorCode.FAULT.value: 500}


def page(request: Request, secret: str) -> Response:
    """`GET /v/РЯДОК`: 404 `absence`, 302 на вхід без сесії чи сторінка картки під сесією."""
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
        if card is None:
            return _absent()
        owner = session(request)
        if owner is None:
            return needed(view.PATH + secret)
        return _render(tx, card, secret, owner, None)


def picture(request: Request, secret: str, h: str) -> Response:
    """`GET /v/РЯДОК/h-…`: байти малюнка цієї картки лише під сесією; інакше 302 на вхід чи 404 `absence`."""
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
        if card is None:
            return _absent()
        if session(request) is None:
            return needed(view.PATH + secret)
        if h not in images(tx, card.card.value):
            return _absent()
        try:
            data, mime = read_image(tx, h)
        except Unreadable:
            return _absent()
    return Response(data, media_type=mime, headers=PICTURE_HEADERS)


async def add(request: Request, secret: str, body: bytes) -> Response:
    """`POST /v/РЯДОК`: форма «Add a picture» власника картки; та сама сторінка з кодом підсумку."""
    owner = await run_in_threadpool(session, request)
    target = await run_in_threadpool(_target, secret)
    if target is None:
        return _absent()
    if owner is None:
        return stale(view.PATH + secret)
    if owner != target.showcase.value:
        return frame.refusal(ErrorCode.OWNERSHIP.value, "ownership", 403)
    if len(body) > ARMOR_MAX_IMAGE_BYTES + FORM_OVERHEAD:
        return await run_in_threadpool(_answer, secret, owner, ErrorCode.SIZE.value)
    fields = await _fields(request, body)
    if fields is None:
        return await run_in_threadpool(_answer, secret, owner, ErrorCode.FAULT.value)
    sealed, data = fields
    payload = unseal_payload(sealed, _FORM, FORM_LIFETIME)
    if payload is None or payload["owner"] != owner or payload["card"] != target.card.value:
        return stale(view.PATH + secret)
    if not data:
        return await run_in_threadpool(_answer, secret, owner, EMPTY)
    return await run_in_threadpool(_put, secret, owner, target, data)


def data(request: Request, secret: str, body: bytes | None) -> Response:
    """`/v/РЯДОК/data` (картка 57): `GET` (`body` None) із сесією чи `POST` з відповіддю passkey → JSON картки;
    інакше 404 `absence` чи 401 `token` / `absence`."""
    cors = {} if body is None else _CORS
    with db.connect() as conn, db.transaction(conn) as tx:
        opened = view.opened(tx, secret) is not None
    if not opened:
        return _refused(ErrorCode.ABSENCE, 404, cors)
    if body is None:
        if session(request) is None:
            return _refused(ErrorCode.TOKEN, 401, cors)
    else:
        fields = passkey.form_fields(body, _CREDENTIAL)
        signed = None if fields is None else passkey.view_signed(secret, fields["ceremony"], fields["credential"])
        if isinstance(signed, passkey.Missing):
            return _refused(ErrorCode.ABSENCE, 401, cors)
        if signed is None:
            return _refused(ErrorCode.TOKEN, 401, cors)
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
        record = None if card is None else _data(tx, card)
    if record is None:
        return _refused(ErrorCode.ABSENCE, 404, cors)
    content = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return Response(content, media_type="application/json", headers={**DATA_HEADERS, **cors})


def data_options(secret: str, body: bytes) -> Response:
    """`POST /v/РЯДОК/data/options` (картка 57): параметри passkey для віконця; 404 `absence`, поле — 400 `field`."""
    with db.connect() as conn, db.transaction(conn) as tx:
        opened = view.opened(tx, secret) is not None
    if not opened:
        return _refused(ErrorCode.ABSENCE, 404, _CORS)
    if body:
        return _refused(ErrorCode.FIELD, 400, _CORS)
    record = passkey.delete_options(passkey.view_ceremony(secret))
    return json_response(record, 200, {"Cache-Control": Fixed("http.cache.no_store"), **_cors_fixed()})


def _cors_fixed() -> dict[str, Fixed]:
    return {"Access-Control-Allow-Origin": Fixed("http.cors.any")}


def _refused(code: ErrorCode, status: int, cors: dict[str, str]) -> Response:
    headers: dict[str, Fixed] = {"Cache-Control": Fixed("http.cache.no_store")}
    if cors:
        headers.update(_cors_fixed())
    return json_response(refusal_record(Refusal(code)), status, headers)


type _Plain = str | None | list[str] | list[dict[str, str]] | dict[str, str]


def _data(tx: psycopg.Connection[tuple[object, ...]], card: view.Opened) -> dict[str, _Plain] | None:
    """JSON картки для людини (картка 57); текст чи малюнок, що вже не читається, — None."""
    try:
        text = member.member_text(tx, card.words)
    except member.Unreadable:
        return None

    def name(value: Code) -> str:
        return vocab.label(tx, value).value

    pictures: list[dict[str, str]] = []
    for h in images(tx, card.card.value):
        try:
            raw, mime = read_image(tx, h)
        except Unreadable:
            return None
        pictures.append({"type": mime, "data": base64.b64encode(raw).decode("ascii")})
    return {
        "card": card.card.value,
        "member": card.showcase.value,
        "kind": name(card.kind),
        "written_in": name(card.lang),
        "speaks": [name(value) for value in card.langs],
        "country": None if card.country is None else name(card.country),
        "open_until": day(card.expires_at.astimezone(UTC)),
        "member_text": {"text": text.text, "lang": text.lang.value, "author": text.author.value},
        "pictures": pictures,
    }


def script() -> Response:
    """`/static/picture.js` форми «Add a picture»."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _target(secret: str) -> image.Target | None:
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
    return None if card is None else image.Target(card.card, card.showcase)


async def _fields(request: Request, body: bytes) -> tuple[str, bytes] | None:
    """Поля `form` і `picture` (байти файлу, не більше межі й одного байта) з тіла `body`; не та форма — None."""
    sent = False

    async def receive() -> Message:
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    try:
        async with Request(request.scope, receive).form(max_files=1, max_fields=2) as form:
            sealed, chosen = form.get("form"), form.get("picture")
            if not isinstance(sealed, str) or not isinstance(chosen, UploadFile) or len(form) != 2:
                return None
            return sealed, await chosen.read(ARMOR_MAX_IMAGE_BYTES + 1)
    except (MultiPartException, ValueError):
        return None


def _put(secret: str, owner: str, target: image.Target, data: bytes) -> Response:
    with db.connect() as conn:
        with db.transaction(conn) as tx:
            result = image.put_image(tx, target, data, None)
        if isinstance(result, Refusal):
            code = result.code.value
        else:
            code = ACCEPTED if result.state == ACCEPTED else ErrorCode.REJECTION.value
        with db.transaction(conn) as tx:
            card = view.opened(tx, secret)
            if card is None:
                return _absent()
            return _render(tx, card, secret, owner, code)


def _answer(secret: str, owner: str, code: str) -> Response:
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
        if card is None:
            return _absent()
        return _render(tx, card, secret, owner, code)


def _render(tx: psycopg.Connection[tuple[object, ...]], card: view.Opened, secret: str, owner: str, code: str | None) -> Response:
    """Сторінка картки; `code` — підсумок форми (у `data-code` і словом у `#status`)."""
    try:
        text = member.member_text(tx, card.words)
    except member.Unreadable:
        return _absent()

    def name(value: Code) -> str:
        return escape(vocab.label(tx, value).value, quote=True)

    kind = name(card.kind)
    rows = [
        ("card.number", escape(card.card.value, quote=True)),
        ("card.member", escape(card.showcase.value, quote=True)),
        ("card.kind", kind),
        ("card.written_in", name(card.lang)),
        ("card.speaks", ", ".join(name(value) for value in card.langs)),
        *((("card.country", name(card.country)),) if card.country is not None else ()),
        ("card.open_until", escape(day(card.expires_at.astimezone(UTC)), quote=True)),
    ]
    pictures = images(tx, card.card.value)
    lines = [f"<h1>{kind}</h1>", frame.member(text), "<dl>"]
    for key, value in rows:
        lines += [f"<dt>{frame.word(key)}</dt>", f"<dd>{value}</dd>"]
    lines.append("</dl>")
    if pictures:
        lines.append(f"<h2>{frame.word('card.pictures')}</h2>")
        path = escape(view.PATH + secret, quote=True)
        lines += [f'<p><img class="picture" src="{path}/{escape(h, quote=True)}" alt=""></p>' for h in pictures]
    if owner == card.showcase.value:
        lines += _form(card.card, secret, owner, code)
    main = "<main>" if code is None else f'<main data-code="{escape(code, quote=True)}">'
    status = 200 if code is None else _STATUS.get(code, 400)
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=status, headers=HEADERS)


def _form(card: Id, secret: str, owner: str, code: str | None) -> list[str]:
    """Форма «Add a picture» власника картки (слова `picture.*`), рядок стану зі словом підсумку `code`."""
    mb = str(ARMOR_MAX_IMAGE_MB)
    said, tone = _SAID.get(code, (None, None)) if code is not None else (None, None)
    toned = "" if tone is None else f' data-tone="{tone}"'
    shown = "" if said is None else frame.word(said, mb=mb)
    sealed = escape(seal_payload({"owner": owner, "card": card.value}).value, quote=True)
    # Слова станів для скрипту: «Sending…» і кожен підсумок; `data-tone` — рамка рядка стану.
    said_all = (*_SAID.items(), ("sending", ("picture.sending", None)))
    states = [
        f'<p hidden data-state="{state}" data-tone="{tone_of or ""}">{frame.word(key, mb=mb)}</p>'
        for state, (key, tone_of) in said_all
    ]
    return [
        f"<h2>{frame.word('picture.title')}</h2>",
        f'<p class="hint-above">{frame.word("picture.hint", mb=mb)}</p>',
        f'<p id="status" role="status" tabindex="-1"{toned}>{shown}</p>',
        (
            f'<form id="picture-form" method="post" action="{escape(view.PATH + secret, quote=True)}"'
            f' enctype="multipart/form-data" data-max="{ARMOR_MAX_IMAGE_BYTES}">'
        ),
        f'<input type="hidden" name="form" value="{sealed}">',
        '<p class="choose">',
        '<input type="file" id="picture" name="picture" class="file" accept="image/jpeg,image/png,image/bmp">',
        f'<label for="picture" class="button secondary" id="choose">{frame.word("picture.choose")}</label>',
        "</p>",
        '<p id="preview" hidden><img id="chosen" class="picture" alt=""></p>',
        f'<p><button type="submit" class="primary" id="send">{frame.word("picture.send")}</button></p>',
        (
            '<p class="alone" id="another-line" hidden><button type="button" class="link" id="another">'
            f"{frame.word('picture.another')}</button></p>"
        ),
        "</form>",
        *states,
        '<script src="/static/picture.js"></script>',
    ]


def _absent() -> HTMLResponse:
    return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
