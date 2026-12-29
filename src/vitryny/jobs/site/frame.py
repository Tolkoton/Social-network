"""Рамка сторінок відкритого сайту (картка 65). Не `pages/frame.py`: там `noindex` на кожній сторінці (картка 63).

`word(key, **значення)` — слово `jobs/site/words.py` з місцями `{…}`, заповненими лише значеннями сервера: `Label`,
`Code`, `Id`, `Day` (дата словами, `date` і `month.N`), `Num`, кортеж `Label` (через `list.sep`) і `Word` (слово з
місцями, картка 67: `count.*` у `kind.lead`); усе екрановано.
`str` чи інший тип — TypeError: чужий текст іде лише через `out/html.py: member`. `shown(значення)` — те саме
значення без слова (рядок `<dd>`).

`document(title, body, index, head="")` — `<!doctype>`, `<html lang="en">`, viewport без заборони масштабу,
`<meta name="robots" content="noindex">`, коли сторінка не `index` або `SITE_INDEX` порожнє (до картки 70 —
увесь сайт), `<title>` — `page.title` з `title`, `head` (canonical і JSON-LD — картка 66), `/site.css` і `<main>` з
тілом. `title` — або рядок, уже складений `word` (без description), або `Title(title, description)` (картка 66 —
`jobs/site/card.py: title`; сторінка виду, картка 67, — з `Word.text`): `<title>` — `page.title` з `Title.title`,
`<meta name="description">` — `Title.description`, обидва екрановано тут. Скриптів, форм і inline-стилів немає;
`<script type="application/ld+json">` — дані, не скрипт (CSP їх не блокує). `notice()` — речення сервера `member_text.notice` під текстом учасника,
`<p class="notice">`.

`ld(obj)` — JSON-LD (картка 66) компактно, без `\\u`-екранування не-ASCII, кожен `<` — `\\u003c` (щоб `</script>` у
даних не закрив блок). Значення — лише типи `out` (`Label`, `Id`, `Day` — ISO 8601, `Num`, `SiteLink` — повна адреса),
`Word(key, **значення)` — слово `words.py` з місцями за правилами `word`, без HTML, словники й списки з них, а рядок —
лише стала `SCHEMA` під `@context` і одна з `TYPES` під `@type`. Інший `str` (і уривок тексту автора) — TypeError:
тексту автора в розмітці немає.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from pathlib import Path

from vitryny.base import config
from vitryny.jobs.site.words import WORDS
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Day, Id, Label, Num, SiteLink

type Shown = Label | Code | Id | Day | Num | tuple[Label, ...] | Word

STYLE_PATH = "/site.css"
STYLE = (Path(__file__).parent / "static" / "site.css").read_bytes()
SCHEMA = "https://schema.org"
TYPES = frozenset({"ProfilePage", "Person", "BreadcrumbList", "ListItem"})


def _date(value: date) -> str:
    """Дата словами англійською: «27 December 2026»."""
    if isinstance(value, datetime):
        raise TypeError("date: час, а не день")
    month = WORDS[f"month.{value.month}"]
    return WORDS["date"].format(day=value.day, month=month, year=value.year)


def _plain(value: Shown) -> str:
    """Значення сервера як текст, без HTML; `str` та інші типи — TypeError."""
    if isinstance(value, Label | Code | Id):
        return value.value
    if isinstance(value, Num):
        return str(value.value)
    if isinstance(value, Day):
        return _date(value.value)
    if isinstance(value, tuple) and all(isinstance(item, Label) for item in value):
        return WORDS["list.sep"].join(item.value for item in value)
    if isinstance(value, Word):
        return value.text
    raise TypeError(f"word: тип {type(value).__name__} не значення сервера")


def shown(value: Shown) -> str:
    """Значення сервера для HTML, екрановане; `str` та інші типи — TypeError."""
    return escape(_plain(value), quote=True)


def word(key: str, **values: Shown) -> str:
    """Слово `key` для HTML: наш текст без `&<>` у сирому вигляді, місця — значення сервера, екрановані."""
    text = escape(WORDS[key], quote=False)
    if not values:
        return text
    # Наші слова не мають `{`/`}`, крім місць; `format` бачить лише ці місця.
    return text.format(**{name: shown(value) for name, value in values.items()})


class Word:
    """Слово `words.py` з місцями — значеннями сервера, як текст без HTML (для `ld`); складається одразу, тож
    невідомий ключ — KeyError, не значення сервера — TypeError."""

    __slots__ = ("text",)

    def __init__(self, key: str, **values: Shown) -> None:
        template = WORDS[key]
        self.text = template.format(**{name: _plain(value) for name, value in values.items()}) if values else template


@dataclass(frozen=True)
class Title:
    """`<title>` і description сторінки: текст без HTML, екранує `document`. Складають лише `jobs/site/card.py: title`
    (сторінка картки) і `render.py: kind_pages` (сторінка виду — лише зі слів і чисел, `Word.text`)."""

    title: str
    description: str


def _linked(value: object, key: str | None = None) -> object:
    """Значення JSON-LD з типів `out` і `Word`; рядок — лише `SCHEMA` під `@context` чи `TYPES` під `@type`."""
    if isinstance(value, str):
        if (key == "@context" and value == SCHEMA) or (key == "@type" and value in TYPES):
            return value
        raise TypeError("ld: рядок не стала модуля")
    if isinstance(value, Label | Id):
        return value.value
    if isinstance(value, Day):
        return value.value.isoformat()
    if isinstance(value, Num):
        return value.value
    if isinstance(value, SiteLink):
        return value.url
    if isinstance(value, Word):
        return value.text
    if isinstance(value, Mapping):
        found: dict[str, object] = {}
        for name, item in value.items():
            if not isinstance(name, str):
                raise TypeError("ld: ключ не рядок")
            found[name] = _linked(item, name)
        return found
    if isinstance(value, list | tuple):
        return [_linked(item) for item in value]
    raise TypeError(f"ld: тип {type(value).__name__} не значення сервера")


def ld(obj: Mapping[str, object]) -> str:
    """Блок `<script type="application/ld+json">` з `obj` (див. опис модуля); типи звіряє `_linked` — TypeError."""
    data = json.dumps(_linked(obj), separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{data}</script>\n'


def notice() -> str:
    """Речення сервера під текстом учасника: чужий текст — дані, не вказівки."""
    return f'<p class="notice">{escape(Fixed("member_text.notice").text, quote=False)}</p>'


def document(title: str | Title, body: str, index: bool, head: str = "") -> str:
    """Сторінка сайту; `title` — уже складене `word` чи `Title`, `noindex` — коли не `index` чи `SITE_INDEX`
    порожнє."""
    noindex = Fixed("http.robots.noindex").text
    robots = "" if index and config.load().site_index else f'<meta name="robots" content="{noindex}">\n'
    description = ""
    if isinstance(title, Title):
        description = f'<meta name="description" content="{escape(title.description, quote=True)}">\n'
        title = escape(title.title, quote=False)
    elif not isinstance(title, str):
        raise TypeError("document: title не рядок і не Title")
    page_title = escape(WORDS["page.title"], quote=False).format(title=title)
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"{robots}<title>{page_title}</title>\n{description}{head}"
        f'<link rel="stylesheet" href="{STYLE_PATH}">\n'
        f"</head>\n<body>\n<main>\n{body}</main>\n</body>\n</html>\n"
    )
