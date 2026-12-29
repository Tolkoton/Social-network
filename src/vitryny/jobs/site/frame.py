"""Рамка сторінок відкритого сайту (картка 65). Не `pages/frame.py`: там `noindex` на кожній сторінці (картка 63).

`word(key, **значення)` — слово `jobs/site/words.py` з місцями `{…}`, заповненими лише значеннями сервера: `Label`,
`Code`, `Id`, `Day` (дата словами, `date` і `month.N`), `Num`, кортеж `Label` (через `list.sep`), `Word` (слово з
місцями, картка 67: `count.*` у `kind.lead`), `Fixed` (речення сервера `out/texts.py`, картка 68: `member_text.notice`),
`Link` (адреса від `BASE_URL`: адреса MCP на `/join`) і `Mono(значення)` — те саме значення в `<code>`; усе
екрановано.
`str` чи інший тип — TypeError: чужий текст іде лише через `out/html.py: member`. `shown(значення)` — те саме
значення без слова (рядок `<dd>`).

`document(title, body, index, head="", path=None)` — `<!doctype>`, `<html lang="en">`, viewport без заборони масштабу,
`<meta name="robots" content="noindex">`, коли сторінка не `index` або `SITE_INDEX` порожнє (до картки 70 —
увесь сайт), `<title>` — `page.title` з `title`, `head` (canonical і JSON-LD — картка 66), `/site.css` і `<main>` з
тілом, тоді `<footer>` на кожній сторінці — `report(path)`, `nav.terms` (`/terms`), `nav.privacy` (`/privacy`)
(картка 69), тоді `nav.join` (`/join`; на головній немає — там кнопка, картка 77), `nav.how` (`/how-it-works`), `nav.workshop`
(`/workshop`) (картка 68). `title` — або рядок, уже складений `word` (без description), або
`Title(title, description, whole=False)` (картка 66 — `jobs/site/card.py: title`; сторінка виду, картка 67, — з
`Word.text`; головна, `/join`, `/how-it-works` і Майстерня, картка 68, — `<h1>` і перший абзац): `<title>` —
`page.title` з `Title.title` (`whole` — сам `Title.title`, без повтору назви сайту: головна),
`<meta name="description">` — `Title.description`, обидва екрановано тут. Форм і inline-стилів немає; скрипт — лише `/copy.js` на `/join` (картка 77);
`<script type="application/ld+json">` — дані, не скрипт (CSP їх не блокує). `notice()` — речення сервера `member_text.notice` під текстом учасника,
`<p class="notice">`. `link(path, text)` — посилання на наш шлях з уже складеним словом; `crumbs(steps)` —
`<nav aria-label="Breadcrumb">` і BreadcrumbList (`ld`) з кроків (назва — `Word` чи `Label`, шлях — останній без
нього).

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
from urllib.parse import quote

from vitryny.base import config
from vitryny.jobs.site.words import WORDS
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Day, Id, Label, Link, Num, SiteLink

type Shown = Label | Code | Id | Day | Num | tuple[Label, ...] | Word | Fixed | Link | Mono

STYLE_PATH = "/site.css"
STYLE = (Path(__file__).parent / "static" / "site.css").read_bytes()
COPY_PATH = "/copy.js"
COPY = (Path(__file__).parent / "static" / "copy.js").read_bytes()
SCHEMA = "https://schema.org"
TYPES = frozenset({"ProfilePage", "Person", "BreadcrumbList", "ListItem", "WebSite", "Organization"})
HOME_PATH = "/"
JOIN_PATH = "/join"
HOW_PATH = "/how-it-works"
WORKSHOP_PATH = "/workshop"
TOPIC_PREFIX = "/workshop/"
REPORT_PATH = "/report"
TERMS_PATH = "/terms"
PRIVACY_PATH = "/privacy"
LEGAL = (("nav.terms", TERMS_PATH), ("nav.privacy", PRIVACY_PATH))
FOOTER = (("nav.join", JOIN_PATH), ("nav.how", HOW_PATH), ("nav.workshop", WORKSHOP_PATH))
MAIL_BREAK = "\r\n"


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
    if isinstance(value, Fixed):
        return value.text
    if isinstance(value, Link):
        return value.url
    if isinstance(value, Mono):
        return _plain(value.value)
    raise TypeError(f"word: тип {type(value).__name__} не значення сервера")


def shown(value: Shown) -> str:
    """Значення сервера для HTML, екрановане (`Mono` — у `<code>`); `str` та інші типи — TypeError."""
    text = escape(_plain(value), quote=True)
    return f"<code>{text}</code>" if isinstance(value, Mono) else text


def word(key: str, **values: Shown) -> str:
    """Слово `key` для HTML: наш текст без `&<>` у сирому вигляді, місця — значення сервера, екрановані."""
    text = escape(WORDS[key], quote=False)
    if not values:
        return text
    # Наші слова не мають `{`/`}`, крім місць; `format` бачить лише ці місця.
    return text.format(**{name: shown(value) for name, value in values.items()})


@dataclass(frozen=True)
class Mono:
    """Значення сервера, яке сторінка показує в `<code>` (адреса MCP на `/join`, картка 68)."""

    value: "Label | Code | Id | Num | Link"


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
    whole: bool = False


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


def link(path: str, text: str) -> str:
    """Посилання на наш шлях; `text` — уже складене `word`."""
    return f'<a href="{escape(path, quote=True)}">{text}</a>'


type Step = tuple[Word | Label, str | None]


def crumbs(steps: list[Step]) -> tuple[str, str]:
    """Крихти: `<nav aria-label="Breadcrumb">` (останній крок — без посилання) і BreadcrumbList для `<head>`."""
    lines = [f'<nav aria-label="{word("crumb.label")}">', "<ol>"]
    items: list[dict[str, object]] = []
    for position, (name, path) in enumerate(steps, start=1):
        text = shown(name)
        lines.append(f"<li>{link(path, text) if path is not None else text}</li>")
        item: dict[str, object] = {"@type": "ListItem", "position": Num(position, 1, len(steps)), "name": name}
        if path is not None:
            item["item"] = SiteLink(path)
        items.append(item)
    lines += ["</ol>", "</nav>"]
    trail = {"@context": SCHEMA, "@type": "BreadcrumbList", "itemListElement": items}
    return "\n".join(lines), ld(trail)


def canonical(path: str) -> str:
    """`<link rel="canonical">` сторінки `path` (`SiteLink`)."""
    return f'<link rel="canonical" href="{escape(SiteLink(path).url, quote=True)}">\n'


def contact() -> str:
    """Адреса для скарг (`site.contact`); порожнє — пошти ще немає."""
    return WORDS["site.contact"]


def mail(address: str) -> str:
    """Посилання `mailto:` на нашу адресу з нею ж текстом."""
    shown_address = escape(address, quote=True)
    return f'<a href="mailto:{shown_address}">{shown_address}</a>'


def report(path: str | None) -> str:
    """«Report this page»: `mailto:` з адресою сторінки, коли є `site.contact`, інакше — посилання на `/report`."""
    address = contact()
    if not address or path is None:
        return link(REPORT_PATH, word("card.report"))
    url = SiteLink(path).url
    subject = WORDS["report.subject"].format(url=url)
    lines = (
        WORDS["report.body_page"].format(url=url),
        WORDS["report.body_why"],
        "",
        WORDS["report.body_accurate"],
    )
    target = f"mailto:{address}?subject={quote(subject, safe='')}&body={quote(MAIL_BREAK.join(lines), safe='')}"
    return f'<a href="{escape(target, quote=True)}">{word("card.report")}</a>'


def _footer(path: str | None) -> str:
    """Підвал кожної сторінки: «Report this page», Terms, Privacy, тоді `/join`, `/how-it-works` і Майстерня; на
    головній — без `/join`: там велика кнопка (картка 77)."""
    shown_links = [
        (key, target) for key, target in (*LEGAL, *FOOTER) if not (path == HOME_PATH and target == JOIN_PATH)
    ]
    items = f"<li>{report(path)}</li>"
    items += "".join(f"<li>{link(target, word(key))}</li>" for key, target in shown_links)
    return f"<footer>\n<ul>{items}</ul>\n</footer>\n"


def document(title: str | Title, body: str, index: bool, head: str = "", path: str | None = None) -> str:
    """Сторінка сайту; `title` — уже складене `word` чи `Title`, `noindex` — коли не `index` чи `SITE_INDEX`
    порожнє; `path` — шлях сторінки для «Report this page» (None — 404)."""
    noindex = Fixed("http.robots.noindex").text
    robots = "" if index and config.load().site_index else f'<meta name="robots" content="{noindex}">\n'
    description = ""
    whole = False
    if isinstance(title, Title):
        description = f'<meta name="description" content="{escape(title.description, quote=True)}">\n'
        whole = title.whole
        title = escape(title.title, quote=False)
    elif not isinstance(title, str):
        raise TypeError("document: title не рядок і не Title")
    page_title = title if whole else escape(WORDS["page.title"], quote=False).format(title=title)
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"{robots}<title>{page_title}</title>\n{description}{head}"
        f'<link rel="stylesheet" href="{STYLE_PATH}">\n'
        f"</head>\n<body>\n<main>\n{body}</main>\n{_footer(path)}</body>\n</html>\n"
    )
