"""Сторінка входу (Docs/flow.md, «Що роблять програми», крок 3): назва програми, речення, дві кнопки.

Назва — чужий текст (`client_name` реєстрації): лише тут, на сторінці для людини, і екранована. Інших слів,
крім `pages/words.py`, немає. Параметри запиту — у прихованому полі `flow` (`auth/flow.py: seal`).
Кнопка «Створити вітрину» — `static/passkey.js` (`/static/passkey.js`, без сторонніх бібліотек): бере параметри
з `POST /passkey/new/options`, викликає `navigator.credentials.create` і надсилає форму на `POST /passkey/new`
з полями `flow`, `ceremony`, `credential`. «У мене вже є вітрина» — той самий скрипт: `POST /passkey/existing/options`,
`navigator.credentials.get` і та сама форма на `POST /passkey/existing`. Сама сторінка нічого не пише ні в базу,
ні в журнал. Відмова passkey — сторінка з кодом `rejection` (`rejected`), невідомий passkey — `absence` (`absent`).
"""

from html import escape
from pathlib import Path

from starlette.responses import HTMLResponse, Response

from vitryny.auth.authorize import Flow
from vitryny.auth.flow import seal
from vitryny.out.errors import ErrorCode
from vitryny.out.texts import Fixed
from vitryny.pages.words import WORDS

_HEADERS = {"Content-Security-Policy": "default-src 'self'", "Cache-Control": "no-store"}
_SCRIPT = (Path(__file__).parent / "static" / "passkey.js").read_bytes()


def page(flow: Flow) -> HTMLResponse:
    """200: сторінка входу для доброго запиту."""
    name = "" if flow.client_name is None else f"<h1>{escape(flow.client_name, quote=True)}</h1>\n"
    body = (
        f"{name}<p>{_word('login.sentence')}</p>\n"
        '<form id="login" method="post" action="/passkey/new">\n'
        f'<input type="hidden" name="flow" value="{seal(flow)}">\n'
        '<input type="hidden" name="ceremony" value="">\n'
        '<input type="hidden" name="credential" value="">\n'
        f'<p><button type="button" id="create">{_word("login.create")}</button></p>\n'
        f'<p><button type="button" id="existing">{_word("login.existing")}</button></p>\n'
        "</form>\n"
        '<script src="/static/passkey.js"></script>\n'
    )
    return HTMLResponse(_document(body), headers=_HEADERS)


def refused(error: Fixed) -> HTMLResponse:
    """400: сторінка з кодом OAuth і без переходу — програма чи адреса непевні."""
    return HTMLResponse(_document(f"<p>{escape(error.text)}</p>\n"), status_code=400, headers=_HEADERS)


def rejected() -> HTMLResponse:
    """400: сторінка з кодом `rejection` — passkey не прийнято, нічого не створено."""
    return HTMLResponse(_document(f"<p>{escape(ErrorCode.REJECTION.value)}</p>\n"), status_code=400, headers=_HEADERS)


def absent() -> HTMLResponse:
    """400: сторінка з кодом `absence` — такого passkey немає, нічого не створено."""
    return HTMLResponse(_document(f"<p>{escape(ErrorCode.ABSENCE.value)}</p>\n"), status_code=400, headers=_HEADERS)


def script() -> Response:
    """`/static/passkey.js` сторінки входу."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _word(key: str) -> str:
    # Наші слова: лапки в тексті сторінки безпечні, тож `'` лишається собою.
    return escape(WORDS[key], quote=False)


def _document(body: str) -> str:
    return (
        '<!doctype html>\n<html lang="uk">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_word('site.title')}</title>\n</head>\n<body>\n{body}</body>\n</html>\n"
    )
