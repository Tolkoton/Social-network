"""Спільна рамка сторінок для людей: заголовки відповіді, документ, слова і сторінка відмови.

`HEADERS` — CSP лише своє (`default-src 'self'`) і без чужих рамок (`frame-ancestors 'none'`, для старих браузерів
ще `X-Frame-Options: DENY`; RFC 9700, 4.16), без кешу. `document(body)` — `<!doctype>`, мова en, viewport без
заборони масштабу, `<meta name="robots" content="noindex">` (у пошук сторінка не йде), `<title>`
«Connect by Interests», `/static/page.css` і `<main>` з тілом. `word(key, **значення)` —
слово `pages/words.py` з місцями `{…}`, заповненими екранованими значеннями (чужий текст — лише так).
`refusal(code, key, status)` — сторінка відмови (усталено 400; картка 40 — 404): `<main data-code="код">`, заголовок і рядок з `refusal.КЛЮЧ.title|line`;
кнопок і переходу немає. `style()` — `/static/page.css` (Docs/page-words.md, «Вигляд усіх сторінок»).
`member(value)` — текст іншого учасника (`MemberText`, картка 01b): `<div class="member-text" data-member-text
data-author="a-…" lang="…">`, текст екрановано, переноси — `<br>` (canary знає цей елемент як законне місце мітки).
`robots()` — `/robots.txt`: `User-agent: *`, `Allow: /`, нічого не забороняє (`out/texts.py`, `http.robots.txt`).
Inline-стилів і inline-скриптів немає: CSP їх не пустить.
"""

from html import escape
from pathlib import Path

from starlette.responses import HTMLResponse, Response

from vitryny.out.texts import Fixed
from vitryny.out.values import MemberText
from vitryny.pages.words import WORDS

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}
_STYLE = (Path(__file__).parent / "static" / "page.css").read_bytes()


def word(key: str, **values: str) -> str:
    """Слово `key` для HTML: наш текст без `&<>` у сирому вигляді, значення місць — екрановані (з лапками)."""
    text = escape(WORDS[key], quote=False)
    if not values:
        return text
    # Наші слова не мають `{`/`}`, крім місць; `format` бачить лише ці місця.
    return text.format(**{name: escape(value, quote=True) for name, value in values.items()})


def member(value: MemberText) -> str:
    """Текст іншого учасника для сторінки: елемент `data-member-text` з автором і мовою, текст екрановано."""
    if not isinstance(value, MemberText):
        raise TypeError("member: не MemberText")
    text = "<br>".join(escape(line, quote=True) for line in value.text.split("\n"))
    return (
        f'<div class="member-text" data-member-text data-author="{escape(value.author.value, quote=True)}"'
        f' lang="{escape(value.lang.value, quote=True)}">{text}</div>'
    )


def document(body: str, main: str = "<main>") -> str:
    """Сторінка: шапка з назвою мережі й стилем, `body` всередині `<main>`."""
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<meta name="robots" content="{Fixed("http.robots.noindex").text}">\n'
        f"<title>{word('site.title')}</title>\n"
        '<link rel="stylesheet" href="/static/page.css">\n'
        f"</head>\n<body>\n{main}\n{body}</main>\n</body>\n</html>\n"
    )


def refusal(code: str, key: str, status: int = 400) -> HTMLResponse:
    """Сторінка відмови (усталено 400) без кнопок і переходу; `code` — наш код (для `vn`), `key` — `refusal.КЛЮЧ`."""
    body = f"<h1>{word(f'refusal.{key}.title')}</h1>\n<p>{word(f'refusal.{key}.line')}</p>\n"
    main = f'<main data-code="{escape(code, quote=True)}">'
    return HTMLResponse(document(body, main), status_code=status, headers=HEADERS)


def style() -> Response:
    """`/static/page.css`."""
    return Response(_STYLE, media_type="text/css", headers={"Cache-Control": "no-cache"})


def robots() -> Response:
    """`/robots.txt`: нічого не забороняє — `noindex` ставить кожна відповідь (`web/app.py: _Noindex`)."""
    return Response(Fixed("http.robots.txt").text, media_type="text/plain", headers={"Cache-Control": "no-cache"})
