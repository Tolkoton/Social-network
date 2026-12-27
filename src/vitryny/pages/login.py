"""Сторінка входу (Docs/flow.md, «Що роблять програми», крок 3): назва програми, речення, дві кнопки.

Назва — чужий текст (`client_name` реєстрації): лише тут, на сторінці для людини, і екранована. Інших слів,
крім `pages/words.py`, немає. Параметри запиту — у прихованому полі `flow` (`auth/flow.py: seal`).
Кнопки ще нічого не надсилають: passkey дасть картка 11. Сторінка нічого не пише ні в базу, ні в журнал.
"""

from html import escape

from starlette.responses import HTMLResponse

from vitryny.auth.authorize import Flow
from vitryny.auth.flow import seal
from vitryny.out.texts import Fixed
from vitryny.pages.words import WORDS

_HEADERS = {"Content-Security-Policy": "default-src 'self'", "Cache-Control": "no-store"}


def page(flow: Flow) -> HTMLResponse:
    """200: сторінка входу для доброго запиту."""
    name = "" if flow.client_name is None else f"<h1>{escape(flow.client_name, quote=True)}</h1>\n"
    body = (
        f"{name}<p>{_word('login.sentence')}</p>\n"
        '<form>\n'
        f'<input type="hidden" name="flow" value="{seal(flow)}">\n'
        f'<p><button type="button">{_word("login.create")}</button></p>\n'
        f'<p><button type="button">{_word("login.existing")}</button></p>\n'
        "</form>\n"
    )
    return HTMLResponse(_document(body), headers=_HEADERS)


def refused(error: Fixed) -> HTMLResponse:
    """400: сторінка з кодом OAuth і без переходу — програма чи адреса непевні."""
    return HTMLResponse(_document(f"<p>{escape(error.text)}</p>\n"), status_code=400, headers=_HEADERS)


def _word(key: str) -> str:
    # Наші слова: лапки в тексті сторінки безпечні, тож `'` лишається собою.
    return escape(WORDS[key], quote=False)


def _document(body: str) -> str:
    return (
        '<!doctype html>\n<html lang="uk">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_word('site.title')}</title>\n</head>\n<body>\n{body}</body>\n</html>\n"
    )
