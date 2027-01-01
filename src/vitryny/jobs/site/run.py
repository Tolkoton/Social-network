"""Будівник сайту (картка 65; Docs/architecture.md, «Як складаються сторінки»): читає лише `pub`, пише лише `site`.

`run(full=False, dry=False, scheduled=False) -> Result`:

(а) Один будівник за раз — `pg_try_advisory_lock(3)` (не взято — `busy`). Є `DB_IAM_USER` (Cloud Run) і роль читає
хоч одну таблицю `public` (`read.py: private_tables`) — `exposed`, нічого не складено. Порожні `SITE_ID` чи
`SITE_URL` — `SiteRefused`.

(б) Без `full`: рядка `site.run` немає, живий випуск Hosting — не `site.run.version` (`dry` Hosting не питає), або
`SITE_URL` чи `SITE_INDEX` інші, ніж у `site.run`, — `needs_full`. `scheduled` (запуск з `create_pub_app`, не з
`vn`): `render.RENDER` інший, ніж `site.run.render`, — запуск іде як `full` і пише `render`.

(в) Змінені картки — `pub.change` після `site.run.seq` до `pub.head`, `pub.expiry` з `expires_at` від `site.run.at`
до `now()` і картки сторінок карток, у `site.page.cards` яких є змінена. Картка є в `pub.card` — сторінку складено,
ні — шлях прибрано. Сторінки видів (картка 67, `render.kind_pages`): вид кожної зміненої картки (`pub.card` і
`pub.expiry` дають `kind`), вид, на сторінці якого (`site.page.cards`) є змінена картка, а коли день запуску (UTC)
інший, ніж `site.run.day`, — усі («As of»); карток виду не стало — шлях прибрано. `full` — усі `pub.card` і всі види,
зайві шляхи прибрано. Службові файли (`render.static` і `render.service` — sitemap, robots.txt, llms.txt, файл ключа
IndexNow) — щоразу, з тим, що буде на сайті після запуску: ідуть лише з іншим hash; файла не стало — шлях прибрано.
Майстерня (картка 68, `workshop.py`): сторінка теми — після подій `pub.workshop_change` у ній після `site.run.seq`
(`idea.added`, `idea.argued`, `voting.opened`, `vote.cast`, `voting.closed`, `idea.accepted`, `idea.declined`,
`setting.changed` її важеля), усі теми — після `text.erased` (і `text.removed`: оператор стер текст, картка 69),
`showcase.deleted` і `showcase.merged` (картка 89: тоді ж — і всі картки вітрини, в яку злито, через `pub.change`);
`full` — усі. Тема — усі її сторінки (по `SEARCH_PAGE` ідей, картка 76): сторінки
перескладеної теми, яких цього разу не склалося, прибрано; `idea.withdrawn` (canary зняв свою ідею) — як `idea.added`. Знята оператором картка (`card.removed`, картка 69) — як знята власником. Головна, `/join`,
`/how-it-works` (`about.py`), `/workshop`, `/report`, `/terms` і `/privacy` (картка 69, `legal.py`) тексту учасника
не мають — складаються щоразу, як службові файли, але з
рядком `site.page` (`cards` `{}`) і lastmod за кроком (г); у sitemap і `llms.txt` (`llms.start`) — ті з них і теми, що
мають `index`. Перевірочні вітрини (`probe`, картка 42) на Hosting не йдуть: викладка бере лише `NOT probe`, а `dry` складає і їх
(нічого не викладає).

(г) Сторінку складено з `lastmod` із `site.page`: hash той самий — не змінилась, інакше — ще раз з днем `now()` UTC
(`render.pages`).

(ґ) `dry` — лише `Result`, без Hosting і запису. Змін немає (не `full`) — `site.run` оновлено (курсор, час, день),
`unchanged`. Інакше поза транзакцією: `clone` живої версії (`full` — `create` нової з `hosting.config`), `populate`
змінених і прибраних (`""`), `upload` лише того, що просить Hosting, `finalize`, `release`; тоді одна транзакція —
`site.page` і `site.run`, `released`. Збій Hosting — `HostingFailed`, `site` не змінено: наступний запуск повторить.
Після `released`, коли є `SITE_INDEX` і `INDEXNOW_KEY`, — `indexnow.ping` з адресами сторінок карток і видів, що цим
запуском з'явились, змінились чи зникли (`full` — усі сторінки й прибрані); збій IndexNow стану не міняє й не
повторюється.

(д) `Result.record()` — запис `out`: `state` (`Fixed` `site.state.*`) і `Num` `files` (файлів на сайті після запуску),
`cards` (з них сторінок карток), `kinds` (сторінок видів), `urls` (адрес у sitemap), `sitemap` (`fits` чи `full` —
обрізано до 50 000), `added`, `changed`, `removed`, `uploaded`, `seq` (курсор журналу), `indexnow` (код відповіді чи
`off`, `idle`, `failed`).
"""

import contextlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import psycopg

from vitryny.base import config
from vitryny.cards.address import KIND_PATHS, PAGE_PREFIX, page_path
from vitryny.jobs.site import about, frame, hosting, indexnow, legal, read, render, workshop
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Id, Num, SiteLink
from vitryny.store import db

Connection = psycopg.Connection[tuple[object, ...]]

LOCK = 3
BUSY, EXPOSED, NEEDS_FULL, UNCHANGED, RELEASED, DRY = "busy", "exposed", "needs_full", "unchanged", "released", "dry"
ADDED, CHANGED, SAME, REMOVED = "added", "changed", "same", "removed"
COUNT_HI = 2**31 - 1
SEQ_HI = 2**63 - 1


class SiteRefused(Exception):
    """Будівник не знає, куди викладати: SITE_ID чи SITE_URL порожній."""


class Broken(Exception):
    """Рядок `site` чи `pub` не того виду. Текст без значень."""


@dataclass(frozen=True)
class Result:
    """Підсумок запуску; `before` — курсор до запуску, `paths` — шлях і що з ним (для `vn site build`)."""

    state: str
    files: int = 0
    cards: int = 0
    added: int = 0
    changed: int = 0
    removed: int = 0
    uploaded: int = 0
    seq: int = 0
    before: int | None = None
    paths: tuple[tuple[str, str], ...] = ()
    kinds: int = 0
    urls: int = 0
    sitemap_full: bool = False
    indexnow: Num | Fixed = field(default_factory=lambda: Fixed("site.indexnow.off"))
    pinged: int = 0

    def record(self) -> Value:
        def num(value: int) -> Num:
            return Num(value, 0, COUNT_HI)

        return {
            "state": Fixed(f"site.state.{self.state}"),
            "files": num(self.files),
            "cards": num(self.cards),
            "added": num(self.added),
            "changed": num(self.changed),
            "removed": num(self.removed),
            "uploaded": num(self.uploaded),
            "seq": Num(self.seq, 0, SEQ_HI),
            "kinds": num(self.kinds),
            "urls": num(self.urls),
            "sitemap": Fixed("site.sitemap.full" if self.sitemap_full else "site.sitemap.fits"),
            "indexnow": self.indexnow,
        }


@dataclass(frozen=True)
class Last:
    """Рядок `site.run`."""

    seq: int
    at: datetime
    day: date
    version: str
    url: str
    indexed: bool
    render: int | None


@dataclass(frozen=True)
class Known:
    """Рядок `site.page`: що викладено за шляхом."""

    hash: str
    cards: tuple[str, ...]
    robots: str
    lastmod: date


def last(conn: Connection) -> Last | None:
    """Рядок `site.run` або None."""
    row = conn.execute("SELECT seq, at, day, version, url, indexed, render FROM site.run").fetchone()
    if row is None:
        return None
    seq, at, day, version, url, indexed, render_version = row
    if (
        not isinstance(seq, int)
        or not isinstance(at, datetime)
        or not isinstance(day, date)
        or not isinstance(version, str)
        or not isinstance(url, str)
        or not isinstance(indexed, bool)
        or not (render_version is None or isinstance(render_version, int))
    ):
        raise Broken("site.run: рядок не того виду")
    return Last(seq, at, day, version, url, indexed, render_version)


def known(conn: Connection) -> dict[str, Known]:
    """Усе, що викладено: шлях → `Known`."""
    found: dict[str, Known] = {}
    for path, file_hash, cards, robots, lastmod in conn.execute(
        "SELECT path, hash, cards, robots, lastmod FROM site.page"
    ).fetchall():
        if (
            not isinstance(path, str)
            or not isinstance(file_hash, str)
            or not isinstance(cards, list)
            or not isinstance(robots, str)
            or not isinstance(lastmod, date)
        ):
            raise Broken("site.page: рядок не того виду")
        found[path] = Known(file_hash, tuple(map(str, cards)), robots, lastmod)
    return found


def lastmods(pages: dict[str, Known]) -> dict[str, tuple[date, str]]:
    """Для `render.pages`: шлях → (lastmod, hash) викладеного."""
    return {path: (page.lastmod, page.hash) for path, page in pages.items()}


def _ids(rows: Iterable[tuple[object, ...]]) -> set[str]:
    return {str(row[0]) for row in rows}


@dataclass(frozen=True)
class _Plan:
    """Що складено в знімку: курсор, час, файли, прибрані шляхи і службові файли (числа sitemap)."""

    head: int
    now: datetime
    pages: list[render.Page]
    removed: list[str]
    service: render.Service


def _kinds_of(tx: Connection, cards: set[str]) -> set[str]:
    """Види карток `cards`: з `pub.card` і `pub.expiry` (прострочена картка в `pub.card` уже не видна)."""
    numbers = sorted(cards)
    return _ids(
        tx.execute(
            "SELECT kind FROM card WHERE id = ANY(%s) UNION SELECT kind FROM expiry WHERE card = ANY(%s)",
            (numbers, numbers),
        ).fetchall()
    )


def _topics_changed(tx: Connection, previous: Last, head: int, topics: dict[str, str]) -> set[str]:
    """Теми з подіями `pub.workshop_change` після курсора; подія без теми — усі теми."""
    rows = tx.execute(
        "SELECT DISTINCT topic FROM workshop_change WHERE seq > %s AND seq <= %s", (previous.seq, head)
    ).fetchall()
    found = {row[0] for row in rows}
    if None in found:
        return set(topics)
    return {str(topic) for topic in found if topic in topics}


def _plan(tx: Connection, previous: Last | None, site: dict[str, Known], full: bool, dry: bool) -> _Plan:
    """У знімку `pub`: курсор, `now()`, сторінки змінених карток і видів (чи всіх — `full`), сторінки тем Майстерні
    з подіями (чи всіх), головна, `/join`, `/how-it-works` і `/workshop` (щоразу), службові файли і шляхи, які
    прибрати."""
    row = tx.execute("SELECT (SELECT seq FROM head), now()").fetchone()
    if row is None or not isinstance(row[0], int) or not isinstance(row[1], datetime):
        raise Broken("pub.head: не ціле")
    head, now = row[0], row[1]
    day = now.astimezone(UTC).date()
    known_dates = lastmods(site)
    topics = workshop.paths(tx)
    touched_topics = set(topics) if full or previous is None else _topics_changed(tx, previous, head, topics)
    themed = workshop.topic_pages(tx, touched_topics, day, known_dates)
    themed += [*about.pages(day, known_dates), workshop.hub(tx, day, known_dates)]
    themed += legal.pages(day, known_dates)
    # Перевірочні вітрини — лише в `dry` (картка 42, Уточнення 5).
    if full or previous is None:
        cards = _ids(tx.execute("SELECT id FROM card WHERE %s OR NOT probe", (dry,)).fetchall())
        pages = render.pages(tx, cards, day, known_dates)
        kinds = render.kind_pages(tx, KIND_PATHS, day, known_dates, probe=dry)
        made = {page.path for page in [*pages, *kinds, *themed]}
        removed = sorted(path for path in site if render.is_page(path) and path not in made)
    else:
        changed = _ids(
            tx.execute("SELECT DISTINCT card FROM change WHERE seq > %s AND seq <= %s", (previous.seq, head)).fetchall()
        )
        changed |= _ids(
            tx.execute(
                "SELECT card FROM expiry WHERE expires_at > %s AND expires_at <= %s", (previous.at, now)
            ).fetchall()
        )
        touched = _kinds_of(tx, changed) if changed else set()
        touched |= {
            kind for kind, path in KIND_PATHS.items() if path in site and changed.intersection(site[path].cards)
        }
        if day != previous.day:
            touched = set(KIND_PATHS)
        for path, page in site.items():
            if path.startswith(PAGE_PREFIX) and changed.intersection(page.cards):
                changed.update(page.cards)
        showable = _ids(
            tx.execute(
                "SELECT id FROM card WHERE id = ANY(%s) AND (%s OR NOT probe)", (sorted(changed), dry)
            ).fetchall()
        )
        pages = render.pages(tx, showable, day, known_dates)
        kinds = render.kind_pages(tx, touched, day, known_dates, probe=dry)
        made = {page.path for page in [*pages, *kinds, *themed]}
        gone = [page_path(Id("c", card)) for card in changed] + [KIND_PATHS[kind] for kind in touched]
        # Сторінка теми, якої вже немає в `pub.topic`, і зайві шляхи `/workshop/…`; у перескладеній темі — її сторінки,
        # яких цього разу не склалося (ідей поменшало, картка 76).
        touched_paths = {topics[code] for code in touched_topics}
        gone += [
            path
            for path in site
            if path.startswith(frame.TOPIC_PREFIX)
            and (workshop.topic_base(path) not in topics.values() or workshop.topic_base(path) in touched_paths)
        ]
        removed = sorted(path for path in set(gone) if path in site and path not in made)
    pages += themed
    entries = {path: (page.robots, page.lastmod) for path, page in site.items() if path not in removed}
    entries.update({page.path: (page.robots, page.lastmod) for page in [*pages, *kinds]})
    service = render.service(entries, [*about.starts(), *workshop.starts(tx)])
    other = [*render.static(), *service.pages]
    kept = {page.path for page in other}
    removed += sorted(path for path in site if not render.is_page(path) and path not in kept)
    return _Plan(head, now, [*pages, *kinds, *other], removed, service)


def compose(conn: Connection) -> _Plan:
    """Файли, як склав би їх `vn site build --dry --full` зараз (для `vn site show`): усі картки `pub` з
    перевірочними вітринами, без Hosting і запису. Не поступово: курсор `site.run` пересуває викладка, що не бачить
    перевірочних вітрин, тож поступовий план без них не показав би, що є в `pub`."""
    previous = last(conn)
    site = known(conn)
    with read.snapshot(conn) as tx:
        return _plan(tx, previous, site, True, True)


def _pinged(paths: list[tuple[str, str]], after: set[str], full: bool) -> list[SiteLink]:
    """Адреси для IndexNow: сторінки карток і видів, що з'явились, змінились чи зникли (`full` — усі й прибрані)."""
    if full:
        chosen = {path for path in after if render.is_page(path)}
        chosen |= {path for path, what in paths if what == REMOVED and render.is_page(path)}
    else:
        chosen = {path for path, what in paths if what != SAME and render.is_page(path)}
    return [SiteLink(path) for path in sorted(chosen)]


def run(full: bool = False, dry: bool = False, scheduled: bool = False) -> Result:
    """Один запуск будівника (див. шапку). Збій Hosting — `HostingFailed`, порожні SITE_* — `SiteRefused`."""
    settings = config.load()
    if not settings.site_id or not settings.site_url:
        raise SiteRefused("SITE_ID чи SITE_URL порожній")
    with db.connect() as conn:
        taken = conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()
        if taken is None or taken[0] is not True:
            return Result(BUSY)
        try:
            return _locked(conn, settings, full, dry, scheduled)
        finally:
            with contextlib.suppress(psycopg.Error):
                conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))


def _locked(conn: Connection, settings: config.Settings, full: bool, dry: bool, scheduled: bool) -> Result:
    if settings.db_iam_user:
        with read.snapshot(conn) as tx:
            if read.private_tables(tx) > 0:
                return Result(EXPOSED)
    previous = last(conn)
    if scheduled and previous is not None and previous.render != render.RENDER:
        full = True
    live: str | None = None
    if not full:
        if previous is None or previous.url != settings.site_url or previous.indexed != settings.site_index:
            return Result(NEEDS_FULL, seq=previous.seq if previous else 0, before=previous.seq if previous else None)
        if not dry:
            live = hosting.live(settings.site_id)
            if live != previous.version:
                return Result(NEEDS_FULL, seq=previous.seq, before=previous.seq)
    site = known(conn)
    with read.snapshot(conn) as tx:
        plan = _plan(tx, previous, site, full, dry)
    paths: list[tuple[str, str]] = []
    fresh: list[render.Page] = []
    for page in plan.pages:
        before = site.get(page.path)
        what = ADDED if before is None else SAME if before.hash == page.hash else CHANGED
        paths.append((page.path, what))
        if what != SAME:
            fresh.append(page)
    paths += [(path, REMOVED) for path in plan.removed]
    after = (set(site) - set(plan.removed)) | {page.path for page in plan.pages}
    before_seq = previous.seq if previous is not None else None

    enabled = settings.site_index and bool(settings.indexnow_key)
    urls = _pinged(paths, after, full)
    idle = Fixed("site.indexnow.idle" if enabled else "site.indexnow.off")

    def result(state: str, uploaded: int = 0, pinged: Num | Fixed = idle) -> Result:
        return Result(
            state,
            files=len(after),
            cards=sum(1 for path in after if path.startswith(PAGE_PREFIX)),
            added=sum(1 for _, what in paths if what == ADDED),
            changed=sum(1 for _, what in paths if what == CHANGED),
            removed=len(plan.removed),
            uploaded=uploaded,
            seq=plan.head,
            before=before_seq,
            paths=tuple(paths),
            kinds=sum(1 for path in after if path in KIND_PATHS.values()),
            urls=plan.service.urls,
            sitemap_full=plan.service.full,
            indexnow=pinged,
            pinged=len(urls),
        )

    if dry:
        return result(DRY)
    render_version = render.RENDER if scheduled else (previous.render if previous is not None else None)
    day = plan.now.astimezone(UTC).date()
    if not full and not fresh and not plan.removed and previous is not None:
        with db.transaction(conn) as tx:
            tx.execute(
                "UPDATE site.run SET seq = %s, at = %s, day = %s, render = %s",
                (plan.head, plan.now, day, render_version),
            )
        return result(UNCHANGED)
    # Hosting — поза транзакцією: нова версія, файли, вивантаження, випуск.
    if full or live is None:
        version = hosting.create(settings.site_id, hosting.config(settings.site_index))
        files = {page.file: page.hash for page in plan.pages}
    else:
        version = hosting.clone(settings.site_id, live)
        files = {page.file: page.hash for page in fresh}
        files.update({render.file_of(path): "" for path in plan.removed})
    populated = hosting.populate(version, files)
    bodies = {page.hash: page.body for page in plan.pages}
    for file_hash in sorted(populated.required):
        if file_hash not in bodies:
            raise hosting.HostingFailed("Hosting просить hash, якого будівник не складав")
        hosting.upload(populated.upload_url, file_hash, hosting.packed(bodies[file_hash]))
    hosting.finalize(version)
    hosting.release(settings.site_id, version)
    with db.transaction(conn) as tx:
        for page in fresh:
            tx.execute(
                "INSERT INTO site.page (path, hash, cards, robots, lastmod) VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (path) DO UPDATE SET hash = EXCLUDED.hash, cards = EXCLUDED.cards,"
                " robots = EXCLUDED.robots, lastmod = EXCLUDED.lastmod",
                (page.path, page.hash, list(page.cards), page.robots, page.lastmod),
            )
        if plan.removed:
            tx.execute("DELETE FROM site.page WHERE path = ANY(%s)", (plan.removed,))
        tx.execute(
            "INSERT INTO site.run (one, seq, at, day, version, url, indexed, render)"
            " VALUES (true, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (one) DO UPDATE SET seq = EXCLUDED.seq,"
            " at = EXCLUDED.at, day = EXCLUDED.day, version = EXCLUDED.version, url = EXCLUDED.url,"
            " indexed = EXCLUDED.indexed, render = EXCLUDED.render",
            (plan.head, plan.now, day, version, settings.site_url, settings.site_index, render_version),
        )
    # IndexNow — після випуску; збій стану `released` не міняє і не повторюється.
    pinged = indexnow.ping(urls) if enabled else idle
    return result(RELEASED, len(populated.required), pinged)
