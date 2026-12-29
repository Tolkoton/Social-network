"""Файли відкритого сайту (картка 65; Docs/architecture.md, «Сторінка вітрини»): ті самі дані — ті самі байти.

`Page(path, body, cards, robots, lastmod)` — шлях без `.html` (`/p/c-…`, `/404`, `/site.css`), байти, картки, з яких
складено, правило robots сторінки (`index` чи `noindex`; чи вона справді в пошуку, вирішує ще `SITE_INDEX`) і дата
«Updated». Файл на Hosting (`file`) — HTML: шлях + `.html` (`cleanUrls` віддає його без `.html`); решта — шлях.

`pages(tx, cards, day, lastmods)` — сторінки карток `c-…` зі знімка `pub` (`read.py: snapshot`). Картки немає в
`pub.card` чи її текст уже не читається (`Unreadable`) — сторінки немає. `lastmods` — що викладено: шлях → (lastmod,
hash). Сторінку складено з викладеним lastmod: hash той самий — сторінка не змінилась; інакше (і нової) — ще раз з
`day`. Назви — з `vocab` (у знімку — `pub.code`).

Сторінка картки (картки 65–66), по порядку: `<nav aria-label="Breadcrumb">` — `Home` (`/`) › назва виду
(`KIND_PATHS`) › `list.item` без посилання; `<h1>` `card.heading`, текст — увесь, `out/html.py: member`
(`data-member-text`, `lang` автора), і `frame.notice()`; «Ask your AI agent:» з реченням про c- і посилання
`card.connect` на `/join`; `<h2>` `facts.heading` і `<dl>` — картка, вітрина, вид (посилання на сторінку виду), мова
тексту, мови, країна (коли є), «Open until» (день `expires_at`, UTC), «Updated» (`lastmod`); `<h2>` `card.similar`,
`notice()` і до `SIMILAR_MAX` схожих — той самий відбір, що `similar` у `card_publish` (`cards/index.py: near`),
вектором цієї картки з колекції (`retrieval.collections.vector`, як `search` для своєї), без перевірочних вітрин (крім
сторінки перевірочної), порядок — схожість, тоді новіші, тоді менший номер; пункт — посилання `list.item` і уривок
`member(value, EXCERPT_CHARS)`; схожих немає (чи вектора) — розділу немає; посилання `card.report` на `/report`.
`<head>`: `jobs/site/card.py: title` (`<title>` і description), `<link rel="canonical">` (`SiteLink` сторінки) і два
JSON-LD (`frame.ld`): ProfilePage (`name` — `card.heading`, `dateModified` — «Updated», `mainEntity` — Person з
`alternateName` і `identifier` a-) і BreadcrumbList (кроки `<nav>`). `cards` — сама картка й схожі на ній: знята
схожа перескладає сторінку (`run.py`).

`robots` — `noindex`, коли текст коротший за `TEXT_MIN_CHARS` або в колекції виду картки є старша картка `pub.card`
іншої вітрини зі схожістю за змістом від `DUPLICATE_MIN` (0–100, як у `search`); інакше `index`. Сторінка є на сайті в
обох випадках. Збій Agent Retrieval — `RetrievalFailed`: запуск нічого не викладає, наступний повторить.

`static()` — `/site.css` (`static/site.css`) і `/404` (`missing.title`, `missing.line`; Hosting віддає `404.html` на
кожну адресу, якої немає).

`RENDER` — версія вигляду: +1 у кожній картці, що міняє вигляд сторінок; будівник з `create_pub_app`, побачивши
інший `site.run.render`, складає весь сайт (`run.py`).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html import escape as html_escape

import psycopg

from vitryny import vocab
from vitryny.cards import index
from vitryny.cards.address import KIND_PATHS, page_path
from vitryny.human import member
from vitryny.jobs.site import card as card_title
from vitryny.jobs.site import frame, hosting
from vitryny.out import html
from vitryny.out.values import Code, Day, Id, Label, MemberText, Num, SiteLink
from vitryny.retrieval import collections as retrieval
from vitryny.settings.start import DUPLICATE_MIN, EXCERPT_CHARS, SIMILAR_MAX, TEXT_MIN_CHARS

Connection = psycopg.Connection[tuple[object, ...]]

RENDER = 2
INDEX = "index"
NOINDEX = "noindex"
MISSING_PATH = "/404"
HOME_PATH = "/"
JOIN_PATH = "/join"
REPORT_PATH = "/report"
HTML_SUFFIX = ".html"
CSS_TYPE = "text/css"
ACTIVE = "active"
POSITION_HI = 3


class Broken(Exception):
    """Рядок `pub.card` не того виду: у базу писали повз `cards`. Текст без значень."""


def file_of(path: str) -> str:
    """Шлях файла на Hosting: HTML — з `.html`, стиль — як є."""
    return path if path == frame.STYLE_PATH else path + HTML_SUFFIX


@dataclass(frozen=True)
class Page:
    """Файл сайту: шлях без `.html`, байти, картки, правило robots, дата «Updated»."""

    path: str
    body: bytes
    cards: tuple[str, ...]
    robots: str
    lastmod: date

    @property
    def file(self) -> str:
        return file_of(self.path)

    @property
    def hash(self) -> str:
        return hosting.digest(self.body)


@dataclass(frozen=True)
class _Similar:
    """Пункт «Similar points of interest»: номер і уривок (`data-member-text`)."""

    card: Id
    excerpt: str


@dataclass(frozen=True)
class _Card:
    """Усе для сторінки картки, крім дати «Updated»."""

    card: Id
    showcase: Id
    kind_code: str
    kind: Label
    value: MemberText
    lang: Label
    langs: tuple[Label, ...]
    country: Label | None
    until: Day
    similar: tuple[_Similar, ...]
    robots: str


@dataclass(frozen=True)
class _Row:
    """Рядок `pub.card` для сторінки."""

    card: Id
    showcase: Id
    kind: str
    words: str
    lang: str
    langs: tuple[str, ...]
    country: str | None
    expires_at: datetime
    created_at: datetime
    probe: bool


_COLUMNS = "id, showcase, kind, words, lang, langs, country, expires_at, created_at, probe"


def _parsed(value: object) -> _Row:
    if not isinstance(value, tuple) or len(value) != 10:
        raise Broken("pub.card: рядок не того виду")
    number, owner, kind, words, lang, langs, country, expires_at, created_at, probe = value
    if (
        not isinstance(langs, list)
        or not isinstance(expires_at, datetime)
        or not isinstance(created_at, datetime)
        or not isinstance(probe, bool)
    ):
        raise Broken("pub.card: рядок не того виду")
    try:
        return _Row(
            Id("c", str(number)),
            Id("a", str(owner)),
            str(kind),
            str(words),
            str(lang),
            tuple(map(str, langs)),
            None if country is None else str(country),
            expires_at,
            created_at,
            probe,
        )
    except ValueError:
        raise Broken("pub.card: рядок не того виду") from None


def _similar(tx: Connection, row: _Row, values: Sequence[float] | None) -> tuple[_Similar, ...]:
    """Схожі картки (див. опис модуля): відбір `card_publish`, без перевірочних вітрин для звичайної сторінки."""
    if values is None:
        return ()
    found = dict(index.near(tx, row.showcase, row.card, row.kind, row.langs, values))
    if not found:
        return ()
    rows = [
        _parsed(item)
        for item in tx.execute(
            f"SELECT {_COLUMNS} FROM card WHERE id = ANY(%s) AND (%s OR NOT probe)", (sorted(found), row.probe)
        ).fetchall()
    ]
    rows.sort(key=lambda item: item.card.value)
    rows.sort(key=lambda item: item.created_at, reverse=True)
    rows.sort(key=lambda item: found[item.card.value], reverse=True)
    listed: list[_Similar] = []
    for item in rows:
        if len(listed) == SIMILAR_MAX:
            break
        try:
            text = member.member_text(tx, Id("h", item.words))
        except member.Unreadable:
            continue
        listed.append(_Similar(item.card, html.member(text, EXCERPT_CHARS)))
    return tuple(listed)


def _duplicate(tx: Connection, row: _Row, values: Sequence[float] | None) -> bool:
    """Чи є в колекції виду картки старша картка `pub.card` іншої вітрини зі схожістю від `DUPLICATE_MIN`."""
    if values is None:
        return False
    numbers = [
        number
        for number, similarity in retrieval.query(row.kind, {"state": ACTIVE}, values, DUPLICATE_MIN)
        if number != row.card.value and similarity is not None
    ]
    if not numbers:
        return False
    found = tx.execute(
        "SELECT 1 FROM card WHERE id = ANY(%s) AND kind = %s AND showcase <> %s AND (%s OR NOT probe)"
        " AND (created_at, id) < (%s, %s) LIMIT 1",
        (numbers, row.kind, row.showcase.value, row.probe, row.created_at, row.card.value),
    ).fetchone()
    return found is not None


def _data(tx: Connection, value: object) -> _Card | None:
    """Дані сторінки з рядка `pub.card`; текст не читається чи коду немає в `pub.code` — None."""
    row = _parsed(value)
    try:
        text = member.member_text(tx, Id("h", row.words))
        name = {code: vocab.label(tx, Code(code)) for code in {row.kind, row.lang, *row.langs}}
        if row.country is not None:
            name[row.country] = vocab.label(tx, Code(row.country))
    except (member.Unreadable, KeyError):
        return None
    except ValueError:
        raise Broken("pub.card: рядок не того виду") from None
    if row.kind not in KIND_PATHS:
        raise Broken("pub.card: вид без сторінки виду")
    values = retrieval.vector(row.kind, row.card.value)
    short = len(text.text) < TEXT_MIN_CHARS
    robots = NOINDEX if short or _duplicate(tx, row, values) else INDEX
    return _Card(
        row.card,
        row.showcase,
        row.kind,
        name[row.kind],
        text,
        name[row.lang],
        tuple(name[item] for item in row.langs),
        None if row.country is None else name[row.country],
        Day(row.expires_at.astimezone(UTC).date()),
        _similar(tx, row, values),
        robots,
    )


def _link(path: str, text: str) -> str:
    """Посилання на наш шлях; `text` — уже складене `frame.word`."""
    return f'<a href="{path}">{text}</a>'


def _head(data: _Card, lastmod: date) -> str:
    """canonical і JSON-LD сторінки картки."""
    path = page_path(data.card)
    heading = frame.Word("card.heading", kind=data.kind, card=data.card)
    profile = {
        "@context": frame.SCHEMA,
        "@type": "ProfilePage",
        "name": heading,
        "dateModified": Day(lastmod),
        "mainEntity": {"@type": "Person", "alternateName": data.showcase, "identifier": data.showcase},
    }
    crumbs = {
        "@context": frame.SCHEMA,
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": Num(1, 1, POSITION_HI),
                "name": frame.Word("crumb.home"),
                "item": SiteLink(HOME_PATH),
            },
            {
                "@type": "ListItem",
                "position": Num(2, 1, POSITION_HI),
                "name": data.kind,
                "item": SiteLink(KIND_PATHS[data.kind_code]),
            },
            {
                "@type": "ListItem",
                "position": Num(3, 1, POSITION_HI),
                "name": frame.Word("list.item", card=data.card),
            },
        ],
    }
    canonical = html_escape(SiteLink(path).url)
    return f'<link rel="canonical" href="{canonical}">\n' + frame.ld(profile) + frame.ld(crumbs)


def _card_page(data: _Card, lastmod: date) -> Page:
    heading = frame.word("card.heading", kind=data.kind, card=data.card)
    kind_path = KIND_PATHS[data.kind_code]
    facts = [
        ("fact.card", frame.shown(data.card)),
        ("fact.member", frame.shown(data.showcase)),
        ("fact.kind", _link(kind_path, frame.shown(data.kind))),
        ("fact.lang", frame.shown(data.lang)),
        ("fact.langs", frame.shown(data.langs)),
        *((("fact.country", frame.shown(data.country)),) if data.country is not None else ()),
        ("fact.until", frame.shown(data.until)),
        ("fact.updated", frame.shown(Day(lastmod))),
    ]
    lines = [
        f'<nav aria-label="{frame.word("crumb.label")}">',
        "<ol>",
        f"<li>{_link(HOME_PATH, frame.word('crumb.home'))}</li>",
        f"<li>{_link(kind_path, frame.shown(data.kind))}</li>",
        f"<li>{frame.word('list.item', card=data.card)}</li>",
        "</ol>",
        "</nav>",
        f"<h1>{heading}</h1>",
        html.member(data.value),
        frame.notice(),
        f"<p><strong>{frame.word('card.ask_label')}</strong> {frame.word('card.ask', card=data.card)}</p>",
        f"<p>{_link(JOIN_PATH, frame.word('card.connect'))}</p>",
        f"<h2>{frame.word('facts.heading')}</h2>",
        "<dl>",
    ]
    for key, value in facts:
        lines += [f"<dt>{frame.word(key)}</dt>", f"<dd>{value}</dd>"]
    lines.append("</dl>")
    if data.similar:
        lines += [f"<h2>{frame.word('card.similar')}</h2>", frame.notice(), '<ul class="similar">']
        for item in data.similar:
            link = _link(page_path(item.card), frame.word("list.item", card=item.card))
            lines.append(f"<li>{link}\n{item.excerpt}</li>")
        lines.append("</ul>")
    lines.append(f"<p>{_link(REPORT_PATH, frame.word('card.report'))}</p>")
    title = card_title.title(data.kind, data.value)
    body = frame.document(title, "\n".join(lines) + "\n", index=data.robots == INDEX, head=_head(data, lastmod))
    cards = (data.card.value, *(item.card.value for item in data.similar))
    return Page(page_path(data.card), body.encode("utf-8"), cards, data.robots, lastmod)


def pages(tx: Connection, cards: Iterable[str], day: date, lastmods: Mapping[str, tuple[date, str]]) -> list[Page]:
    """Сторінки карток `cards`, що є в `pub.card` і читаються, за номером; `lastmods` — викладене: шлях → (lastmod,
    hash). Збій Agent Retrieval — `RetrievalFailed`."""
    numbers = sorted(set(cards))
    rows = tx.execute(f"SELECT {_COLUMNS} FROM card WHERE id = ANY(%s) ORDER BY id", (numbers,)).fetchall()
    found: list[Page] = []
    for row in rows:
        data = _data(tx, row)
        if data is None:
            continue
        known = lastmods.get(page_path(data.card))
        if known is not None:
            page = _card_page(data, known[0])
            if page.hash == known[1]:
                found.append(page)
                continue
        found.append(_card_page(data, day))
    return found


def static() -> list[Page]:
    """Службові файли: стиль і сторінка 404; дата — сьогодні (UTC), у байтах її немає."""
    today = datetime.now(UTC).date()
    title = frame.word("missing.title")
    body = f"<h1>{title}</h1>\n<p>{frame.word('missing.line')}</p>\n"
    missing = frame.document(title, body, index=False).encode("utf-8")
    return [
        Page(frame.STYLE_PATH, frame.STYLE, (), NOINDEX, today),
        Page(MISSING_PATH, missing, (), NOINDEX, today),
    ]
