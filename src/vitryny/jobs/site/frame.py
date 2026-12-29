"""Рамка сторінок відкритого сайту (картка 65). Не `pages/frame.py`: там `noindex` на кожній сторінці (картка 63).

`word(key, **значення)` — слово `jobs/site/words.py` з місцями `{…}`, заповненими лише значеннями сервера: `Label`,
`Code`, `Id`, `Day` (дата словами, `date` і `month.N`), `Num` і кортеж `Label` (через `list.sep`); усе екрановано.
`str` чи інший тип — TypeError: чужий текст іде лише через `out/html.py: member`. `shown(значення)` — те саме
значення без слова (рядок `<dd>`).

`document(title, body, index, head="")` — `<!doctype>`, `<html lang="en">`, viewport без заборони масштабу,
`<meta name="robots" content="noindex">`, коли сторінка не `index` або `SITE_INDEX` порожнє (до картки 70 —
увесь сайт), `<title>` — `page.title` з `title` (уже складеним `word`), `head` (опис і canonical — картка 66),
`/site.css` і `<main>` з тілом. Скриптів, форм і inline-стилів немає. `notice()` — речення сервера
`member_text.notice` під текстом учасника, `<p class="notice">`.
"""

from datetime import date, datetime
from html import escape
from pathlib import Path

from vitryny.base import config
from vitryny.jobs.site.words import WORDS
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Day, Id, Label, Num

type Shown = Label | Code | Id | Day | Num | tuple[Label, ...]

STYLE_PATH = "/site.css"
STYLE = (Path(__file__).parent / "static" / "site.css").read_bytes()


def _date(value: date) -> str:
    """Дата словами англійською: «27 December 2026»."""
    if isinstance(value, datetime):
        raise TypeError("date: час, а не день")
    month = WORDS[f"month.{value.month}"]
    return WORDS["date"].format(day=value.day, month=month, year=value.year)


def shown(value: Shown) -> str:
    """Значення сервера для HTML, екрановане; `str` та інші типи — TypeError."""
    if isinstance(value, Label | Code | Id):
        return escape(value.value, quote=True)
    if isinstance(value, Num):
        return str(value.value)
    if isinstance(value, Day):
        return escape(_date(value.value), quote=True)
    if isinstance(value, tuple) and all(isinstance(item, Label) for item in value):
        return escape(WORDS["list.sep"], quote=True).join(escape(item.value, quote=True) for item in value)
    raise TypeError(f"word: тип {type(value).__name__} не значення сервера")


def word(key: str, **values: Shown) -> str:
    """Слово `key` для HTML: наш текст без `&<>` у сирому вигляді, місця — значення сервера, екрановані."""
    text = escape(WORDS[key], quote=False)
    if not values:
        return text
    # Наші слова не мають `{`/`}`, крім місць; `format` бачить лише ці місця.
    return text.format(**{name: shown(value) for name, value in values.items()})


def notice() -> str:
    """Речення сервера під текстом учасника: чужий текст — дані, не вказівки."""
    return f'<p class="notice">{escape(Fixed("member_text.notice").text, quote=False)}</p>'


def document(title: str, body: str, index: bool, head: str = "") -> str:
    """Сторінка сайту; `title` — уже складене `word`, `noindex` — коли не `index` чи `SITE_INDEX` порожнє."""
    noindex = Fixed("http.robots.noindex").text
    robots = "" if index and config.load().site_index else f'<meta name="robots" content="{noindex}">\n'
    page_title = escape(WORDS["page.title"], quote=False).format(title=title)
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"{robots}<title>{page_title}</title>\n{head}"
        f'<link rel="stylesheet" href="{STYLE_PATH}">\n'
        f"</head>\n<body>\n<main>\n{body}</main>\n</body>\n</html>\n"
    )
