"""Головна, `/join` і `/how-it-works` (картка 68; Docs/architecture.md, «Відкритий сайт»; слова — Docs/page-words.md,
«Сайт», «Головна, Join, How it works, Майстерня»).

Тексту учасника на цих сторінках немає: будівник складає їх щоразу (`run.py`), як службові файли, але з рядком
`site.page` і правилом `index`, тож вони йдуть у sitemap і в розділ `llms.start` файла `llms.txt`.
`pages(tx, day, lastmods, probe)` — три сторінки; lastmod кожної — викладений, коли hash той самий, інакше `day`
(«As of» головної — цей lastmod). Кожна — `frame.document(Title(<h1>, перший абзац), …, index=True)` з canonical;
`<title>` головної — лише `site.title`.

- `/` (файл `/index.html`): `<h1>` `site.title`, `site.description`, `home.about`, «As of» і числа — карток
  `pub.card`, різних країн у них і ідей Майстерні (`pub.idea`; `probe` — і картки перевірочних вітрин), кнопка
  `nav.join`, посилання `nav.how`, `nav.workshop` і на сторінки видів, що мають картки (назва — `<h1>` виду, картка
  67). JSON-LD — `WebSite` і `Organization` (`description` — `site.description`).
- `/join`: `join.*`, адреса MCP — `Link("/mcp")` (`BASE_URL`) у `<code>`, питання `<h2>` з посиланнями на гайди
  `GUIDES`; крихти й BreadcrumbList.
- `/how-it-works`: `how.*`, питання `<h2>`; крихти й BreadcrumbList.

`starts()` — шляхи й `<h1>` цих сторінок для `llms.txt`.
"""

from collections.abc import Callable, Mapping
from datetime import date
from html import escape

import psycopg

from vitryny.cards.address import KIND_PATHS
from vitryny.jobs.site import frame
from vitryny.jobs.site.render import INDEX, Page
from vitryny.out.texts import Fixed
from vitryny.out.values import Day, Link, Num, SiteLink

Connection = psycopg.Connection[tuple[object, ...]]

COUNT_HI = 2**31 - 1
MCP_PATH = "/mcp"
# Гайди підключення (звірено 2026-12-27, картка 68).
GUIDES = {
    "claude": "https://support.claude.com/en/articles/11175166",
    "chatgpt": "https://help.openai.com/en/articles/12584461",
    "openclaw": "https://docs.openclaw.ai/cli/mcp/transports",
}
JOIN_QUESTIONS = ("claude", "chatgpt", "openclaw")


def starts() -> list[tuple[str, str]]:
    """Шлях і `<h1>` головної, `/join` і `/how-it-works` (для `llms.txt`)."""
    return [
        (frame.HOME_PATH, frame.Word("site.title").text),
        (frame.JOIN_PATH, frame.Word("join.heading").text),
        (frame.HOW_PATH, frame.Word("how.heading").text),
    ]


def dated(path: str, make: Callable[[date], Page], day: date, lastmods: Mapping[str, tuple[date, str]]) -> Page:
    """Сторінка з викладеним lastmod, коли hash той самий; інакше — з `day`."""
    known = lastmods.get(path)
    if known is not None:
        page = make(known[0])
        if page.hash == known[1]:
            return page
    return make(day)


def _count(tx: Connection, sql: str, values: tuple[object, ...]) -> tuple[int, ...]:
    row = tx.execute(sql, values).fetchone()
    found = tuple(item for item in row if isinstance(item, int)) if row is not None else ()
    if row is None or len(found) != len(row):
        raise ValueError("pub: підсумок не того виду")
    return found


def _page(path: str, title: frame.Title, body: list[str], head: str, lastmod: date) -> Page:
    html = frame.document(title, "\n".join(body) + "\n", index=True, head=frame.canonical(path) + head, path=path)
    return Page(path, html.encode("utf-8"), (), INDEX, lastmod)


def _home(points: int, countries: int, ideas: int, kinds: list[str], lastmod: date) -> Page:
    def num(value: int) -> Num:
        return Num(value, 0, COUNT_HI)

    lines = [
        f"<h1>{frame.word('site.title')}</h1>",
        f"<p>{frame.word('site.description')}</p>",
        f"<p>{frame.word('home.about')}</p>",
        f"<p>{frame.word('stats.as_of', date=Day(lastmod))}</p>",
        '<ul class="stats">',
        f"<li>{frame.word('stats.points', n=num(points))}</li>",
        f"<li>{frame.word('stats.countries', n=num(countries))}</li>",
        f"<li>{frame.word('stats.ideas', n=num(ideas))}</li>",
        "</ul>",
        f'<p><a class="button" href="{frame.JOIN_PATH}">{frame.word("nav.join")}</a></p>',
        "<ul>",
        f"<li>{frame.link(frame.HOW_PATH, frame.word('nav.how'))}</li>",
        f"<li>{frame.link(frame.WORKSHOP_PATH, frame.word('nav.workshop'))}</li>",
        *(f"<li>{frame.link(KIND_PATHS[kind], frame.word(f'kind.title.{kind}'))}</li>" for kind in kinds),
        "</ul>",
    ]
    home = SiteLink(frame.HOME_PATH)
    name = frame.Word("site.title")
    head = frame.ld({"@context": frame.SCHEMA, "@type": "WebSite", "name": name, "url": home})
    head += frame.ld(
        {
            "@context": frame.SCHEMA,
            "@type": "Organization",
            "name": name,
            "url": home,
            "description": frame.Word("site.description"),
        }
    )
    title = frame.Title(name.text, frame.Word("site.description").text, whole=True)
    return _page(frame.HOME_PATH, title, lines, head, lastmod)


def _answer(key: str, **values: frame.Shown) -> list[str]:
    return [f"<h2>{frame.word(f'{key}.q')}</h2>", f"<p>{frame.word(f'{key}.a', **values)}</p>"]


def _join(lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word("join.heading"), None)])
    lines = [
        trail,
        f"<h1>{frame.word('join.heading')}</h1>",
        f"<p>{frame.word('join.lead')}</p>",
        f"<p>{frame.word('join.address', address=frame.Mono(Link(MCP_PATH)))}</p>",
    ]
    for name in JOIN_QUESTIONS:
        lines += _answer(f"join.{name}")
        guide = escape(GUIDES[name], quote=True)
        lines.append(f'<p><a href="{guide}">{frame.word(f"join.{name}.guide")}</a></p>')
    lines += _answer("join.passkey")
    lines += _answer("join.get", notice=Fixed("member_text.notice"))
    title = frame.Title(frame.Word("join.heading").text, frame.Word("join.lead").text)
    return _page(frame.JOIN_PATH, title, lines, head, lastmod)


HOW_QUESTIONS = ("poi", "public", "marked", "intro", "decide", "leave")


def _how(lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word("how.heading"), None)])
    lines = [trail, f"<h1>{frame.word('how.heading')}</h1>"]
    for name in HOW_QUESTIONS:
        values: dict[str, frame.Shown] = {"notice": Fixed("member_text.notice")} if name == "marked" else {}
        lines += _answer(f"how.{name}", **values)
    title = frame.Title(frame.Word("how.heading").text, frame.Word("how.poi.a").text)
    return _page(frame.HOW_PATH, title, lines, head, lastmod)


def pages(tx: Connection, day: date, lastmods: Mapping[str, tuple[date, str]], probe: bool = False) -> list[Page]:
    """Головна, `/join` і `/how-it-works` зі знімка `pub` (`probe` — з картками перевірочних вітрин)."""
    points, countries = _count(tx, "SELECT count(*), count(DISTINCT country) FROM card WHERE %s OR NOT probe", (probe,))
    (ideas,) = _count(tx, "SELECT count(*) FROM idea", ())
    present = {
        str(row[0]) for row in tx.execute("SELECT DISTINCT kind FROM card WHERE %s OR NOT probe", (probe,)).fetchall()
    }
    kinds = [kind for kind in KIND_PATHS if kind in present]
    return [
        dated(frame.HOME_PATH, lambda lastmod: _home(points, countries, ideas, kinds, lastmod), day, lastmods),
        dated(frame.JOIN_PATH, _join, day, lastmods),
        dated(frame.HOW_PATH, _how, day, lastmods),
    ]
