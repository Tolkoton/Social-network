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
тексту, мови, країна (коли є), «Trust» (довіра вітрини, картка 55: `pub.trust`, рядка ще немає — 0), «Open until»
(день `expires_at`, UTC), «Updated» (`lastmod`); `<h2>` `card.similar`,
`notice()` і до `SIMILAR_MAX` схожих — той самий відбір, що `similar` у `card_publish` (`cards/index.py: near`),
вектором цієї картки з колекції (`retrieval.collections.vector`, як `search` для своєї), без перевірочних вітрин (крім
сторінки перевірочної), порядок — схожість, тоді новіші, тоді менший номер; пункт — посилання `list.item` і уривок
`member(value, EXCERPT_CHARS)`; схожих немає (чи вектора) — розділу немає; `frame.report` (картка 69: `mailto:` з
адресою сторінки, коли є `site.contact`, інакше — `/report`).
`<head>`: `jobs/site/card.py: title` (`<title>` і description), `<link rel="canonical">` (`SiteLink` сторінки) і два
JSON-LD (`frame.ld`): ProfilePage (`name` — `card.heading`, `dateModified` — «Updated», `mainEntity` — Person з
`alternateName` і `identifier` a-) і BreadcrumbList (кроки `<nav>`). `cards` — сама картка й схожі на ній: знята
схожа перескладає сторінку (`run.py`); новий бал вітрини перескладає сторінки її карток (`trust.computed` у
`pub.change`).

`robots` — `noindex`, коли текст коротший за `TEXT_MIN_CHARS` або в колекції виду картки є старша картка `pub.card`
іншої вітрини зі схожістю за змістом від `DUPLICATE_MIN` (0–100, як у `search`); інакше `index`. Сторінка є на сайті в
обох випадках. Збій Agent Retrieval — `RetrievalFailed`: запуск нічого не викладає, наступний повторить.

`static()` — `/site.css` (`static/site.css`), `/copy.js` (`static/copy.js`, кнопки «Copy» на `/join`, картка 77) і `/404` (`missing.title`, `missing.line`; Hosting віддає `404.html` на
кожну адресу, якої немає).

Сторінка виду (картка 67; Docs/architecture.md, «Сторінки видів») — `kind_pages(tx, kinds, day, lastmods, probe)`: на
кожен вид з `kinds`, що має хоч одну картку `pub.card` (`probe` — і картки перевірочних вітрин), адреса
`KIND_PATHS[kind]`; карток немає — сторінки немає (404). По порядку: `<nav aria-label="Breadcrumb">` — `Home` (`/`) ›
назва виду без посилання; `<h1>` `kind.title.<kind>`; `<p>` `kind.lead` («As of» — день `day`, UTC; скільки карток,
різних країн і мов текстів — `count.*`; жодна картка не має країни — `kind.lead_nowhere`); `<h2>` `kind.fresh`,
`notice()` і до `KIND_FRESH` найновіших карток (новіші, тоді менший номер; текст не читається — пункт пропущено):
посилання `list.item` і уривок `member(value, EXCERPT_CHARS)`; `frame.report` (картка 69). `<head>`:
`Title(kind.title, той самий абзац)` — лише слова й числа, canonical `SiteLink(KIND_PATHS[kind])`, BreadcrumbList
(`ld`). `cards` — показані картки. `robots` — `index`, коли карток виду не менше `KIND_MIN_CARDS`, інакше `noindex`.
lastmod — викладений, коли hash той самий, інакше `day`.

Службові файли (картка 67) — `service(entries)`, щоразу, як `static()`; `entries` — що буде на сайті після запуску:
шлях → (robots, lastmod). `sitemap(entries)` → `/sitemap.xml`: `urlset` сторінок карток і видів з правилом `index`,
`loc` — `SiteLink`, `lastmod` — `YYYY-MM-DD`, без `priority` і `changefreq`; понад `SITEMAP_MAX_URLS` — найновіші за
lastmod (`Service.full`). `robots()` → `/robots.txt`: група названих ботів пошуку й AI і група `*` — `Allow: /`, без
`Disallow` (інакше робот не побачить `noindex`), `Sitemap:`. `llms(kinds)` → `/llms.txt` (https://llmstxt.org/):
назва, `llms.summary`, `llms.about`, розділ `llms.kinds` з посиланнями на сторінки видів з правилом `index` (таких
немає — розділу немає); указівок для AI немає. Є `INDEXNOW_KEY` — ще `/КЛЮЧ.txt` із самим ключем.

Головна, `/join`, `/how-it-works`, Майстерня і сторінки її тем (картка 68) — `about.py` і `workshop.py`, `/report`,
`/terms` і `/privacy` (картка 69) — `legal.py`; `is_page`
знає і їх (sitemap, IndexNow), а `llms.txt` — розділ `llms.start` з їхніми `<h1>`. Підвал кожної сторінки —
`frame.document`.

`RENDER` — версія вигляду: +1 у кожній картці, що міняє вигляд сторінок; будівник з `create_pub_app`, побачивши
інший `site.run.render`, складає весь сайт (`run.py`).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape

import psycopg

from vitryny import vocab
from vitryny.base import config
from vitryny.cards import index
from vitryny.cards.address import KIND_PATHS, PAGE_PREFIX, page_path
from vitryny.human import member
from vitryny.jobs.site import card as card_title
from vitryny.jobs.site import frame, hosting, indexnow
from vitryny.out import html
from vitryny.out.values import Code, Day, Id, Label, MemberText, Num, SiteLink
from vitryny.retrieval import collections as retrieval
from vitryny.settings.start import (
    DUPLICATE_MIN,
    EXCERPT_CHARS,
    KIND_FRESH,
    KIND_MIN_CARDS,
    SIMILAR_MAX,
    SITEMAP_MAX_URLS,
    TEXT_MIN_CHARS,
)

Connection = psycopg.Connection[tuple[object, ...]]

RENDER = 7
TRUST_HI = 2**31 - 1  # `trust.value` — integer бази (`rep/trust.py: TRUST_HI`)
INDEX = "index"
NOINDEX = "noindex"
MISSING_PATH = "/404"
HOME_PATH = frame.HOME_PATH
JOIN_PATH = frame.JOIN_PATH
HOME_FILE = "/index.html"
# Сторінки без тексту учасника (картка 68, `about.py` і `workshop.py: hub`; картка 69 — `legal.py`): складаються
# щоразу.
ABOUT_PATHS = (
    frame.HOME_PATH,
    frame.JOIN_PATH,
    frame.HOW_PATH,
    frame.WORKSHOP_PATH,
    frame.REPORT_PATH,
    frame.TERMS_PATH,
    frame.PRIVACY_PATH,
)
HTML_SUFFIX = ".html"
CSS_TYPE = "text/css"
ACTIVE = "active"
POSITION_HI = 3
COUNT_HI = 2**31 - 1
ROBOTS_PATH = "/robots.txt"
SITEMAP_PATH = "/sitemap.xml"
LLMS_PATH = "/llms.txt"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
# Боти пошуку й AI (прочитано 2026-12-27: developers.openai.com/api/docs/bots, support.claude.com/en/articles/8896518,
# docs.perplexity.ai/guides/bots, developers.google.com/search/docs/crawling-indexing/google-common-crawlers).
BOTS = (
    "Googlebot",
    "Bingbot",
    "OAI-SearchBot",
    "Claude-SearchBot",
    "PerplexityBot",
    "Applebot",
    "GPTBot",
    "ClaudeBot",
    "Google-Extended",
)
KIND_ORDER = tuple(KIND_PATHS)


class Broken(Exception):
    """Рядок `pub.card` не того виду: у базу писали повз `cards`. Текст без значень."""


def file_of(path: str) -> str:
    """Шлях файла на Hosting: HTML (без розширення в шляху) — з `.html`, головна — `/index.html`; `/site.css`,
    `.txt`, `.xml` — як є."""
    if path == HOME_PATH:
        return HOME_FILE
    return path if "." in path.rsplit("/", 1)[-1] else path + HTML_SUFFIX


def is_page(path: str) -> bool:
    """Чи шлях — сторінка (те, що йде в sitemap та IndexNow): картки, виду, головна, `/join`, `/how-it-works`,
    Майстерня і її теми (картка 68), `/report`, `/terms`, `/privacy` (картка 69)."""
    return path.startswith((PAGE_PREFIX, frame.TOPIC_PREFIX)) or path in KIND_PATHS.values() or path in ABOUT_PATHS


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
    trust: Num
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
    found = tx.execute("SELECT value FROM trust WHERE showcase = %s", (row.showcase.value,)).fetchone()
    trust = found[0] if found is not None else 0
    if not isinstance(trust, int):
        raise Broken("pub.trust: рядок не того виду")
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
        Num(trust, 0, TRUST_HI),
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
        ("fact.trust", frame.shown(data.trust)),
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
    lines.append(f"<p>{frame.report(page_path(data.card))}</p>")
    title = card_title.title(data.kind, data.value)
    body = frame.document(
        title, "\n".join(lines) + "\n", index=data.robots == INDEX, head=_head(data, lastmod), path=page_path(data.card)
    )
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
    """Службові файли: стиль, скрипт «Copy» і сторінка 404; дата — сьогодні (UTC), у байтах її немає."""
    today = datetime.now(UTC).date()
    title = frame.word("missing.title")
    body = f"<h1>{title}</h1>\n<p>{frame.word('missing.line')}</p>\n"
    missing = frame.document(title, body, index=False).encode("utf-8")
    return [
        Page(frame.STYLE_PATH, frame.STYLE, (), NOINDEX, today),
        Page(frame.COPY_PATH, frame.COPY, (), NOINDEX, today),
        Page(MISSING_PATH, missing, (), NOINDEX, today),
    ]


@dataclass(frozen=True)
class _Fresh:
    """Пункт «Newest points of interest»: номер і уривок (`data-member-text`)."""

    card: Id
    excerpt: str


def _count(one: str, many: str, value: int) -> frame.Word:
    """`count.<one>` (одна) чи `count.<many>` (кілька): число через `Num`."""
    if value == 1:
        return frame.Word(f"count.{one}")
    return frame.Word(f"count.{many}", count=Num(value, 0, COUNT_HI))


def _lead(day: date, points: int, countries: int, langs: int) -> frame.Word:
    """Перший абзац сторінки виду: «As of …» з числами."""
    if countries == 0:
        return frame.Word(
            "kind.lead_nowhere",
            date=Day(day),
            points=_count("point", "points", points),
            langs=_count("lang", "langs", langs),
        )
    return frame.Word(
        "kind.lead",
        date=Day(day),
        points=_count("point", "points", points),
        countries=_count("country", "countries", countries),
        langs=_count("lang", "langs", langs),
    )


def _fresh(tx: Connection, kind: str, probe: bool) -> tuple[_Fresh, ...]:
    """До `KIND_FRESH` найновіших карток виду, що читаються: новіші, тоді менший номер."""
    listed: list[_Fresh] = []
    rows = tx.execute(
        "SELECT id, words FROM card WHERE kind = %s AND (%s OR NOT probe) ORDER BY created_at DESC, id",
        (kind, probe),
    )
    for number, words in rows:
        if len(listed) == KIND_FRESH:
            break
        try:
            card = Id("c", str(number))
            text = member.member_text(tx, Id("h", str(words)))
        except member.Unreadable:
            continue
        except ValueError:
            raise Broken("pub.card: рядок не того виду") from None
        listed.append(_Fresh(card, html.member(text, EXCERPT_CHARS)))
    return tuple(listed)


def _kind_page(tx: Connection, kind: str, day: date, probe: bool) -> Page | None:
    """Сторінка виду `kind` з днем `day` (див. опис модуля); карток виду немає чи назви в `pub.code` — None."""
    row = tx.execute(
        "SELECT count(*), count(DISTINCT country), count(DISTINCT lang) FROM card WHERE kind = %s AND (%s OR NOT probe)",
        (kind, probe),
    ).fetchone()
    if row is None:
        raise Broken("pub.card: підсумку немає")
    points, countries, langs = row
    if not isinstance(points, int) or not isinstance(countries, int) or not isinstance(langs, int):
        raise Broken("pub.card: підсумок не того виду")
    if points == 0:
        return None
    try:
        name = vocab.label(tx, Code(kind))
    except KeyError:
        return None
    path = KIND_PATHS[kind]
    heading = frame.Word(f"kind.title.{kind}")
    lead = _lead(day, points, countries, langs)
    fresh = _fresh(tx, kind, probe)
    robots = INDEX if points >= KIND_MIN_CARDS else NOINDEX
    lines = [
        f'<nav aria-label="{frame.word("crumb.label")}">',
        "<ol>",
        f"<li>{_link(HOME_PATH, frame.word('crumb.home'))}</li>",
        f"<li>{frame.shown(name)}</li>",
        "</ol>",
        "</nav>",
        f"<h1>{frame.word(f'kind.title.{kind}')}</h1>",
        f"<p>{frame.shown(lead)}</p>",
    ]
    if fresh:
        lines += [f"<h2>{frame.word('kind.fresh')}</h2>", frame.notice(), '<ul class="similar">']
        for item in fresh:
            link = _link(page_path(item.card), frame.word("list.item", card=item.card))
            lines.append(f"<li>{link}\n{item.excerpt}</li>")
        lines.append("</ul>")
    lines.append(f"<p>{frame.report(path)}</p>")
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
            {"@type": "ListItem", "position": Num(2, 1, POSITION_HI), "name": name},
        ],
    }
    head = f'<link rel="canonical" href="{html_escape(SiteLink(path).url)}">\n' + frame.ld(crumbs)
    title = frame.Title(heading.text, lead.text)
    body = frame.document(title, "\n".join(lines) + "\n", index=robots == INDEX, head=head, path=path)
    return Page(path, body.encode("utf-8"), tuple(item.card.value for item in fresh), robots, day)


def kind_pages(
    tx: Connection, kinds: Iterable[str], day: date, lastmods: Mapping[str, tuple[date, str]], probe: bool = False
) -> list[Page]:
    """Сторінки видів `kinds`, що мають картки `pub.card`; `lastmods` — викладене: шлях → (lastmod, hash); `probe` —
    і картки перевірочних вітрин (`dry`, `vn site show`, canary)."""
    wanted = set(kinds)
    found: list[Page] = []
    for kind in KIND_ORDER:
        if kind not in wanted:
            continue
        page = _kind_page(tx, kind, day, probe)
        if page is None:
            continue
        known = lastmods.get(page.path)
        if known is not None and known[1] == page.hash:
            page = Page(page.path, page.body, page.cards, page.robots, known[0])
        found.append(page)
    return found


def _text(path: str, text: str) -> Page:
    """Службовий файл (не сторінка): правило `noindex`, дата — сьогодні (UTC), у байтах її немає."""
    return Page(path, text.encode("utf-8"), (), NOINDEX, datetime.now(UTC).date())


def sitemap(entries: Mapping[str, tuple[str, date]]) -> tuple[Page, int, bool]:
    """`/sitemap.xml` зі сторінок карток і видів з правилом `index`; скільки адрес і чи обрізано до
    `SITEMAP_MAX_URLS`."""
    listed = [(path, lastmod) for path, (robots, lastmod) in entries.items() if robots == INDEX and is_page(path)]
    listed.sort(key=lambda item: item[0])
    listed.sort(key=lambda item: item[1], reverse=True)
    full = len(listed) > SITEMAP_MAX_URLS
    kept = sorted(listed[:SITEMAP_MAX_URLS])
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', f'<urlset xmlns="{SITEMAP_NS}">']
    for path, lastmod in kept:
        lines.append(f"<url><loc>{xml_escape(SiteLink(path).url)}</loc><lastmod>{lastmod.isoformat()}</lastmod></url>")
    lines.append("</urlset>")
    return _text(SITEMAP_PATH, "\n".join(lines) + "\n"), len(kept), full


def robots() -> Page:
    """`/robots.txt`: названі боти й `*` — `Allow: /`, без `Disallow`; `Sitemap:`."""
    lines = [*(f"User-agent: {bot}" for bot in BOTS), "Allow: /", "", "User-agent: *", "Allow: /", ""]
    lines.append(f"Sitemap: {SiteLink(SITEMAP_PATH).url}")
    return _text(ROBOTS_PATH, "\n".join(lines) + "\n")


def llms(kinds: Iterable[str], starts: Sequence[tuple[str, str]] = ()) -> Page:
    """`/llms.txt` (https://llmstxt.org/): назва, підсумок, абзац, розділ `llms.start` — посилання `starts` (шлях і
    `<h1>`, картка 68) — і посилання на сторінки видів `kinds`."""
    shown = set(kinds)
    lines = [
        f"# {frame.Word('site.title').text}",
        "",
        f"> {frame.Word('llms.summary').text}",
        "",
        frame.Word("llms.about").text,
    ]
    if starts:
        lines += ["", f"## {frame.Word('llms.start').text}", ""]
        lines += [f"- [{title}]({SiteLink(path).url})" for path, title in starts]
    links = [
        f"- [{frame.Word(f'kind.title.{kind}').text}]({SiteLink(KIND_PATHS[kind]).url})"
        for kind in KIND_ORDER
        if kind in shown
    ]
    if links:
        lines += ["", f"## {frame.Word('llms.kinds').text}", "", *links]
    return _text(LLMS_PATH, "\n".join(lines) + "\n")


@dataclass(frozen=True)
class Service:
    """Службові файли запуску; `urls` — адрес у sitemap, `full` — sitemap обрізано."""

    pages: tuple[Page, ...]
    urls: int
    full: bool


def service(entries: Mapping[str, tuple[str, date]], starts: Sequence[tuple[str, str]] = ()) -> Service:
    """sitemap, robots.txt, llms.txt і (коли є `INDEXNOW_KEY`) файл ключа; `entries` — що буде на сайті після запуску:
    шлях → (robots, lastmod); `starts` — шлях і `<h1>` сторінок розділу `llms.start` (лише ті, що є в `entries` з
    правилом `index`)."""
    kinds = [kind for kind, path in KIND_PATHS.items() if entries.get(path, (NOINDEX,))[0] == INDEX]
    started = [(path, title) for path, title in starts if entries.get(path, (NOINDEX,))[0] == INDEX]
    mapped, urls, full = sitemap(entries)
    found = [mapped, robots(), llms(kinds, started)]
    key = config.load().indexnow_key
    if key:
        found.append(_text(indexnow.key_path(key), key))
    return Service(tuple(found), urls, full)
