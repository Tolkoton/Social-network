"""`/report`, `/terms` і `/privacy` (картка 69; Docs/architecture.md, «Видалення, скарги й закон»; слова — Docs/page-words.md,
«Сайт», «Report, Terms, Privacy»).

Тексту учасника на цих сторінках немає: будівник складає їх щоразу (`run.py`), як `/join` (картка 68), з рядком
`site.page` і правилом `index`, тож вони йдуть у sitemap. `pages(day, lastmods)` — три сторінки; lastmod кожної —
викладений, коли hash той самий, інакше `day` (`about.dated`). Кожна — `frame.document(Title(<h1>, перший абзац), …,
index=True)` з canonical, крихтами `Home › <h1>` і BreadcrumbList.

- `/report`: `report.heading`, `report.lead`; є адреса `site.contact` — `report.email` з посиланням `mailto:`, ні —
  `report.closed`; тоді `report.own` і `report.read`.
- `/terms`: `terms.heading`, `legal.updated` (день `site.legal_updated`), абзаци `terms.*`.
- `/privacy`: `privacy.heading`, `legal.updated`, абзаци `PRIVACY`; тоді `<h2 id="connected-accounts">`
  `privacy.accounts_heading` і абзаци `ACCOUNTS` (картка 79: цю адресу з `#connected-accounts` має програма Meta як
  «Data deletion instructions», deploy/011-accounts.md); є адреса — ще `privacy.questions`.
"""

from collections.abc import Mapping
from datetime import date

from vitryny.jobs.site import frame
from vitryny.jobs.site.about import dated
from vitryny.jobs.site.render import INDEX, Page
from vitryny.jobs.site.words import WORDS
from vitryny.out.values import Day

TERMS = ("operator", "age", "public", "agent", "conduct", "texts", "index", "remove", "leave")
PRIVACY = ("operator", "ask", "keep", "where", "meaning", "copies", "cookies", "agent")
ACCOUNTS = ("accounts", "accounts_off", "accounts_merge", "accounts_erase")  # accounts_merge — картка 89
ACCOUNTS_ANCHOR = "connected-accounts"


def updated() -> date:
    """День, коли змінено слова Terms чи Privacy (`site.legal_updated`)."""
    return date.fromisoformat(WORDS["site.legal_updated"])


def _with_email(key: str, address: str) -> str:
    """Слово `key` з посиланням `mailto:` на місці `{email}` (`frame.word` екранує значення, тож тег — тут)."""
    return frame.word(key).replace("{email}", frame.mail(address))


def _page(path: str, heading: str, lines: list[str], description: str, lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word(heading), None)])
    body = [trail, f"<h1>{frame.word(heading)}</h1>", *lines]
    title = frame.Title(frame.Word(heading).text, description)
    html = frame.document(title, "\n".join(body) + "\n", index=True, head=frame.canonical(path) + head, path=path)
    return Page(path, html.encode("utf-8"), (), INDEX, lastmod)


def _report(lastmod: date) -> Page:
    address = frame.contact()
    lines = [f"<p>{frame.word('report.lead')}</p>"]
    lines.append(
        f"<p>{_with_email('report.email', address)}</p>" if address else f"<p>{frame.word('report.closed')}</p>"
    )
    lines += [f"<p>{frame.word('report.own')}</p>", f"<p>{frame.word('report.read')}</p>"]
    return _page(frame.REPORT_PATH, "report.heading", lines, frame.Word("report.lead").text, lastmod)


def _terms(lastmod: date) -> Page:
    lines = [f"<p>{frame.word('legal.updated', date=Day(updated()))}</p>"]
    lines += [f"<p>{frame.word(f'terms.{name}')}</p>" for name in TERMS]
    return _page(frame.TERMS_PATH, "terms.heading", lines, frame.Word("terms.operator").text, lastmod)


def _privacy(lastmod: date) -> Page:
    address = frame.contact()
    lines = [f"<p>{frame.word('legal.updated', date=Day(updated()))}</p>"]
    lines += [f"<p>{frame.word(f'privacy.{name}')}</p>" for name in PRIVACY]
    lines.append(f'<h2 id="{ACCOUNTS_ANCHOR}">{frame.word("privacy.accounts_heading")}</h2>')
    lines += [f"<p>{frame.word(f'privacy.{name}')}</p>" for name in ACCOUNTS]
    if address:
        lines.append(f"<p>{_with_email('privacy.questions', address)}</p>")
    return _page(frame.PRIVACY_PATH, "privacy.heading", lines, frame.Word("privacy.operator").text, lastmod)


def pages(day: date, lastmods: Mapping[str, tuple[date, str]]) -> list[Page]:
    """`/report`, `/terms` і `/privacy`."""
    return [
        dated(frame.REPORT_PATH, _report, day, lastmods),
        dated(frame.TERMS_PATH, _terms, day, lastmods),
        dated(frame.PRIVACY_PATH, _privacy, day, lastmods),
    ]
