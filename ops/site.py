"""`vn site` — відкритий сайт (картка 65): будівник `jobs/site/run.py` і файли, як він їх складає.

- `build [--dry] [--full] [--list]` — запуск будівника: стан, курсор (до → після), числа (з карткою 67 — сторінок
  видів, адрес у sitemap, чи sitemap обрізано, IndexNow: код відповіді чи «вимкнено»), з `--list` — шляхи й що з
  кожним (added, changed, same, removed). Без `--dry` — лише `--at dev` (інакше код 2): викладає справжній сайт.
  `--dry` нічого не викладає й не пише і складає й сторінки перевірочних вітрин.
- `show ШЛЯХ [--find Р]` — файл, як склав би будівник зараз зі знімка `pub` (і перевірочних вітрин теж): «є»/«немає»,
  розмір, «правило: index | noindex» (правило сторінки), «robots: index | noindex» (з `SITE_INDEX`), «знайдено»/«немає».
  Сторінка виду (`/interests`, …) — як склав би її запуск зараз; головна `/`, `/join`, `/how-it-works`,
  `/workshop` і сторінка теми `/workshop/…` (картка 68) — так само (`about.py`, `workshop.py`); `/sitemap.xml`,
  `/robots.txt`, `/llms.txt` і файл ключа IndexNow — як склав би їх `build --dry --full` зараз (`run.py: compose`).
- `path c-НОМЕР` — шлях сторінки картки, «у pub: є | немає», «викладено: є | немає» (`site.page`).
- `get ШЛЯХ [--find Р] [--expect КОД --wait С]` — GET `SITE_URL`+ШЛЯХ без переходів: код і заголовки; з `--expect`
  — повторює раз на 5 с, доки код не той, до С секунд.

Тексту сторінок не друкує: з тіла — лише «знайдено» чи «немає» за `--find`.
"""

import sys
import time
from datetime import UTC, datetime

import httpx
import psycopg

from vitryny.base import config, ids
from vitryny.cards.address import KIND_PATHS, page_path
from vitryny.human.storage import StorageFailed
from vitryny.jobs.site import about, frame, hosting, legal, read, render, workshop
from vitryny.jobs.site import run as site_run
from vitryny.out.values import Id, Num
from vitryny.retrieval.client import RetrievalFailed
from vitryny.store import db

_TIMEOUT = 30
_POLL_SECONDS = 5
_FAILED = (site_run.BUSY, site_run.EXPOSED, site_run.NEEDS_FULL)


def _found(body: bytes, find: str | None) -> None:
    if find is not None:
        print("знайдено" if find.encode("utf-8") in body else "немає")


def build(profile: str, dry: bool, full: bool, listed: bool) -> int:
    """vn site build: стан, курсор, числа й (з `--list`) шляхи; не той профіль без `--dry` — код 2."""
    command = "vn site build"
    if not dry and profile != "dev":
        print(f"{command}: без --dry — лише --at dev (викладає справжній сайт)", file=sys.stderr)
        return 2
    try:
        result = site_run.run(full=full, dry=dry)
    except (site_run.SiteRefused, config.ConfigRefused) as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2
    except hosting.HostingFailed as failed:
        print(f"{command}: Firebase Hosting — {failed}; site не змінено", file=sys.stderr)
        return 1
    except RetrievalFailed as failed:
        print(f"{command}: Agent Retrieval — {failed}; site не змінено", file=sys.stderr)
        return 1
    except (db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"{command}: база — {type(error).__name__}", file=sys.stderr)
        return 1
    print(f"стан: {result.state}")
    before = "немає" if result.before is None else str(result.before)
    print(f"курсор: {before} → {result.seq}")
    print(f"файлів на сайті: {result.files}")
    print(f"сторінок карток: {result.cards}")
    print(f"нових: {result.added}")
    print(f"змінених: {result.changed}")
    print(f"прибраних: {result.removed}")
    print(f"вивантажено: {result.uploaded}")
    print(f"сторінок видів: {result.kinds}")
    print(
        f"адрес у sitemap: {result.urls}"
        + (" (обрізано до 50 000 найновіших: sitemap full)" if result.sitemap_full else "")
    )
    print(f"indexnow: {_indexnow(result)}")
    if listed:
        for path, what in result.paths:
            print(f"  {path} {what}")
    return 1 if result.state in _FAILED else 0


def _indexnow(result: site_run.Result) -> str:
    """IndexNow для `vn site build`: код відповіді, «вимкнено», «не надіслано» чи «не дійшло»."""
    if isinstance(result.indexnow, Num):
        return f"{result.indexnow.value} (адрес: {result.pinged})"
    words = {
        "site.indexnow.off": "вимкнено",
        "site.indexnow.idle": f"не надіслано (адрес: {result.pinged})",
        "site.indexnow.failed": f"не дійшло (адрес: {result.pinged})",
    }
    return words[result.indexnow.key]


def _composed(conn: psycopg.Connection[tuple[object, ...]], path: str) -> render.Page | None:
    """Файл `path`, як склав би його будівник зараз (зі сторінками перевірочних вітрин)."""
    for page in render.static():
        if page.path == path:
            return page
    kinds = {kind_path: kind for kind, kind_path in KIND_PATHS.items()}
    if path in render.ABOUT_PATHS or path.startswith(frame.TOPIC_PREFIX):
        site = site_run.known(conn)
        today = datetime.now(UTC).date()
        with read.snapshot(conn) as tx:
            topics = {topic_path: code for code, topic_path in workshop.paths(tx).items()}
            if path in topics:
                made = workshop.topic_pages(tx, [topics[path]], today, site_run.lastmods(site))
            elif path in render.ABOUT_PATHS:
                made = [*about.pages(tx, today, site_run.lastmods(site), probe=True)]
                made.append(workshop.hub(tx, today, site_run.lastmods(site)))
                made += legal.pages(today, site_run.lastmods(site))
            else:
                made = []
        return next((page for page in made if page.path == path), None)
    if path in kinds:
        site = site_run.known(conn)
        with read.snapshot(conn) as tx:
            found = render.kind_pages(tx, [kinds[path]], datetime.now(UTC).date(), site_run.lastmods(site), probe=True)
        return found[0] if found else None
    if not path.startswith("/p/"):
        for page in site_run.compose(conn).pages:
            if page.path == path and not render.is_page(path):
                return page
        return None
    try:
        card = Id("c", ids.parse("c", path.removeprefix("/p/")))
    except ValueError:
        return None
    site = site_run.known(conn)
    with read.snapshot(conn) as tx:
        found = render.pages(tx, [card.value], datetime.now(UTC).date(), site_run.lastmods(site))
    return found[0] if found else None


def show(path: str, find: str | None) -> int:
    """vn site show: «є»/«немає», розмір, правило сторінки, robots з SITE_INDEX і `--find`."""
    command = "vn site show"
    try:
        settings = config.load()
        with db.connect() as conn:
            page = _composed(conn, path)
    except config.ConfigRefused as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2
    except (db.DatabaseUnreachable, psycopg.Error, site_run.Broken, render.Broken, workshop.Broken) as error:
        print(f"{command}: база — {type(error).__name__}", file=sys.stderr)
        return 1
    except StorageFailed as failed:
        print(f"{command}: Cloud Storage — {type(failed).__name__}", file=sys.stderr)
        return 1
    except RetrievalFailed as failed:
        print(f"{command}: Agent Retrieval — {failed}", file=sys.stderr)
        return 1
    print(f"шлях: {path}")
    if page is None:
        print("файл: немає")
        return 0
    print("файл: є")
    print(f"на Hosting: {page.file}")
    print(f"розмір: {len(page.body)} байт")
    print(f"правило: {page.robots}")
    robots = render.INDEX if page.robots == render.INDEX and settings.site_index else render.NOINDEX
    print(f"robots: {robots}")
    _found(page.body, find)
    return 0


def path(card: str) -> int:
    """vn site path: шлях сторінки картки, чи вона в pub і чи викладена."""
    command = "vn site path"
    try:
        number = Id("c", ids.parse("c", card))
    except ValueError:
        print(f"{command}: не номер c-", file=sys.stderr)
        return 2
    where = page_path(number)
    try:
        with db.connect() as conn:
            placed = conn.execute("SELECT 1 FROM site.page WHERE path = %s", (where,)).fetchone() is not None
            with read.snapshot(conn) as tx:
                shown = tx.execute("SELECT 1 FROM card WHERE id = %s", (number.value,)).fetchone() is not None
    except config.ConfigRefused as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2
    except (db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"{command}: база — {type(error).__name__}", file=sys.stderr)
        return 1
    print(f"шлях: {where}")
    print(f"у pub: {'є' if shown else 'немає'}")
    print(f"викладено: {'є' if placed else 'немає'}")
    return 0


def get(where: str, find: str | None, expect: int | None, wait: int) -> int:
    """vn site get: GET SITE_URL+ШЛЯХ — код і заголовки; `--expect` — чекає цього коду до `wait` секунд."""
    command = "vn site get"
    try:
        site_url = config.load().site_url
    except config.ConfigRefused as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2
    if not site_url:
        print(f"{command}: SITE_URL порожній", file=sys.stderr)
        return 2
    if not where.startswith("/"):
        print(f"{command}: шлях не з /", file=sys.stderr)
        return 2
    deadline = time.monotonic() + wait
    with httpx.Client(follow_redirects=False, timeout=_TIMEOUT) as client:
        while True:
            try:
                response = client.get(site_url + where)
            except httpx.HTTPError as error:
                print(f"{command}: {type(error).__name__}", file=sys.stderr)
                return 1
            if expect is None or response.status_code == expect or time.monotonic() >= deadline:
                break
            time.sleep(_POLL_SECONDS)
    print(f"код: {response.status_code}")
    for name, value in response.headers.items():
        print(f"{name}: {value}")
    _found(response.content, find)
    good = expect is None or response.status_code == expect
    if find is not None:
        good = good and find.encode("utf-8") in response.content
    return 0 if good else 1
