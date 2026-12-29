"""Файли відкритого сайту (картка 65; Docs/architecture.md, «Сторінка вітрини»): ті самі дані — ті самі байти.

`Page(path, body, cards, robots, lastmod)` — шлях без `.html` (`/p/c-…`, `/404`, `/site.css`), байти, картки, з яких
складено, правило robots сторінки (`index` чи `noindex`; чи вона справді в пошуку, вирішує ще `SITE_INDEX`) і дата
«Updated». Файл на Hosting (`file`) — HTML: шлях + `.html` (`cleanUrls` віддає його без `.html`); решта — шлях.

`pages(tx, cards, day, lastmods)` — сторінки карток `c-…` зі знімка `pub` (`read.py: snapshot`). Картки немає в
`pub.card` чи її текст уже не читається (`Unreadable`) — сторінки немає. `lastmods` — що викладено: шлях → (lastmod,
hash). Сторінку складено з викладеним lastmod: hash той самий — сторінка не змінилась; інакше (і нової) — ще раз з
`day`. Сторінка картки (доповнить картка 66): `<h1>` і `<title>` — `card.heading` (назва виду й номер); текст —
увесь, `out/html.py: member` (`data-member-text`, `lang` автора) і `frame.notice()`; `<h2>` `facts.heading` і `<dl>` —
картка, вітрина, вид, мова тексту, мови, країна (коли є), «Open until» (день `expires_at`, UTC), «Updated»
(`lastmod`). Назви — з `vocab` (у знімку — `pub.code`). `robots` — `index`; `cards` — `(c-…,)`.

`static()` — `/site.css` (`static/site.css`) і `/404` (`missing.title`, `missing.line`; Hosting віддає `404.html` на
кожну адресу, якої немає).

`RENDER` — версія вигляду: +1 у кожній картці, що міняє вигляд сторінок; будівник з `create_pub_app`, побачивши
інший `site.run.render`, складає весь сайт (`run.py`).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime

import psycopg

from vitryny import vocab
from vitryny.cards.address import page_path
from vitryny.human import member
from vitryny.jobs.site import frame, hosting
from vitryny.out import html
from vitryny.out.values import Code, Day, Id, Label

Connection = psycopg.Connection[tuple[object, ...]]

RENDER = 1
INDEX = "index"
NOINDEX = "noindex"
MISSING_PATH = "/404"
HTML_SUFFIX = ".html"
CSS_TYPE = "text/css"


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
class _Card:
    """Усе для сторінки картки, крім дати «Updated»."""

    card: Id
    showcase: Id
    kind: Label
    text: str  # елемент `data-member-text` (`out/html.py: member`)
    lang: Label
    langs: tuple[Label, ...]
    country: Label | None
    until: Day


def _row(tx: Connection, value: object) -> _Card | None:
    """Дані сторінки з рядка `pub.card`; текст не читається чи коду немає в `pub.code` — None."""
    if not isinstance(value, tuple) or len(value) != 8:
        raise Broken("pub.card: рядок не того виду")
    number, owner, kind, words, lang, langs, country, expires_at = value
    if not isinstance(langs, list) or not isinstance(expires_at, datetime):
        raise Broken("pub.card: рядок не того виду")
    try:
        text = member.member_text(tx, Id("h", str(words)))
        name = {code: vocab.label(tx, Code(code)) for code in {str(kind), str(lang), *map(str, langs)}}
        if country is not None:
            name[str(country)] = vocab.label(tx, Code(str(country)))
        return _Card(
            Id("c", str(number)),
            Id("a", str(owner)),
            name[str(kind)],
            html.member(text),
            name[str(lang)],
            tuple(name[str(item)] for item in langs),
            None if country is None else name[str(country)],
            Day(expires_at.astimezone(UTC).date()),
        )
    except (member.Unreadable, KeyError):
        return None
    except ValueError:
        raise Broken("pub.card: рядок не того виду") from None


def _card_page(data: _Card, lastmod: date) -> Page:
    heading = frame.word("card.heading", kind=data.kind, card=data.card)
    facts = [
        ("fact.card", frame.shown(data.card)),
        ("fact.member", frame.shown(data.showcase)),
        ("fact.kind", frame.shown(data.kind)),
        ("fact.lang", frame.shown(data.lang)),
        ("fact.langs", frame.shown(data.langs)),
        *((("fact.country", frame.shown(data.country)),) if data.country is not None else ()),
        ("fact.until", frame.shown(data.until)),
        ("fact.updated", frame.shown(Day(lastmod))),
    ]
    lines = [f"<h1>{heading}</h1>", data.text, frame.notice(), f"<h2>{frame.word('facts.heading')}</h2>", "<dl>"]
    for key, value in facts:
        lines += [f"<dt>{frame.word(key)}</dt>", f"<dd>{value}</dd>"]
    lines.append("</dl>")
    body = frame.document(heading, "\n".join(lines) + "\n", index=True)
    return Page(page_path(data.card), body.encode("utf-8"), (data.card.value,), INDEX, lastmod)


def pages(
    tx: Connection, cards: Iterable[str], day: date, lastmods: Mapping[str, tuple[date, str]]
) -> list[Page]:
    """Сторінки карток `cards`, що є в `pub.card` і читаються, за номером; `lastmods` — викладене: шлях → (lastmod,
    hash)."""
    numbers = sorted(set(cards))
    rows = tx.execute(
        "SELECT id, showcase, kind, words, lang, langs, country, expires_at FROM card WHERE id = ANY(%s) ORDER BY id",
        (numbers,),
    ).fetchall()
    found: list[Page] = []
    for row in rows:
        data = _row(tx, row)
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
