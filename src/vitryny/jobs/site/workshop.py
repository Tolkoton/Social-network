"""Майстерня на відкритому сайті (картка 68; Docs/architecture.md, «Майстерня»; слова — Docs/page-words.md, «Сайт»).

Складають її ті самі функції, що віддають agents `topics` (`workshop/topics.py: listed`, без підписок) і `ideas`
(`workshop/ideas.py: listed`, з аргументами), у знімку `pub` (`read.py: snapshot`): що бачить agent, те й на сайті.
Ідеї перевірочних вітрин (canary, перевірки карток) теж видно: їх бачать і agents.

- `/workshop` — `hub(tx, day, lastmods)`: `<h1>` `workshop.heading`, `workshop.lead`, «As of» (lastmod), теми з
  числами (`workshop.topic`, посилання на сторінку теми), до `WORKSHOP_DECISIONS` останніх рішень оператора
  (`pub.decision`, картка 35; немає — розділу немає), `workshop.ask` і `nav.join`. Складається щоразу, як
  головна (`about.py`).
- `/workshop/<тема>` — `topic_pages(tx, topics, day, lastmods)`: шлях — код без `w.`, `_` → `-` (`topic_path`;
  `w.showcases` — `/workshop/points-of-interest`). `<h1>` — назва теми, абзац `workshop.topic`; `<h2>`
  `workshop.ideas`, під ним раз `frame.notice()`, ідеї за станами: `voting` (раніший `voting_until` першим), `open`,
  `accepted`, `declined`, у стані — як віддає `ideas` (новіші першими); ідей немає — `workshop.empty`. Ідея —
  `<article id="idea-N">`: `idea.heading`, текст автора (`out/html.py: member`, `data-member-text`; не читається —
  `idea.erased`), зв'язок (`idea.version_of`, `idea.combines`), стан (`idea.open`, `idea.voting_until` чи
  `idea.voting_closed`, `idea.accepted` / `idea.declined` з днем події `pub.decision`), голоси (`idea.votes`),
  аргументи за й проти — кожен `member`. Важелів немає (картка 73). Ідеї теми — по `SEARCH_PAGE` на сторінку
  (картка 76, як `ideas`): перша — шлях теми, далі — `/workshop/<тема>/2`, … (`topic_path(code, n)`), внизу —
  `workshop.previous` і `workshop.next` у `<nav>` `workshop.pages`; `<title>` другої й далі — `workshop.page`.
  Ідей `withdrawn` немає. Перебудовує будівник лише теми з подіями `pub.workshop_change` після курсора (`run.py`) — усі
  сторінки теми.

Кожна сторінка — `frame.document(Title(<h1>, перший абзац), …, index=True)`, крихти (`Home › The Workshop › Тема`) і
BreadcrumbList, canonical; текст учасника — лише в `data-member-text`. lastmod — викладений, коли hash той самий,
інакше `day`.
"""

import re
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime

import psycopg

from vitryny.auth import accounts
from vitryny.human.storage import StorageFailed
from vitryny.jobs.site import frame
from vitryny.jobs.site.about import dated
from vitryny.jobs.site.render import INDEX, Page
from vitryny.out import html
from vitryny.out.encode import Value
from vitryny.out.errors import Refusal
from vitryny.out.values import Code, Day, Label, MemberText, Num
from vitryny.settings.start import SEARCH_PAGE, WORKSHOP_DECISIONS
from vitryny.workshop import ideas as workshop_ideas
from vitryny.workshop import topics as workshop_topics

Connection = psycopg.Connection[tuple[object, ...]]

TOPIC_PATHS = {"w.showcases": frame.TOPIC_PREFIX + "points-of-interest"}
STATE_ORDER = ("voting", "open", "accepted", "declined")
COUNT_HI = 2**31 - 1
ACCEPTED, DECLINED = "accepted", "declined"
_NUMBERED = re.compile("(" + re.escape(frame.TOPIC_PREFIX) + r"[^/]+)/[0-9]+")


class Broken(Exception):
    """Відповідь `topics` чи `ideas` не того виду: її складав не `workshop`. Текст без значень."""


def topic_path(code: str, number: int = 1) -> str:
    """Шлях сторінки теми: `w.search` — `/workshop/search`; `w.showcases` — `/workshop/points-of-interest`; сторінка
    `number` від другої (картка 76) — `/workshop/search/2`."""
    base = TOPIC_PATHS[code] if code in TOPIC_PATHS else frame.TOPIC_PREFIX + code.removeprefix("w.").replace("_", "-")
    return base if number == 1 else f"{base}/{number}"


def topic_base(path: str) -> str:
    """Шлях першої сторінки теми для будь-якої її сторінки: `/workshop/search/2` — `/workshop/search`."""
    found = _NUMBERED.fullmatch(path)
    return path if found is None else found.group(1)


def _topics(tx: Connection) -> list[dict[str, Value]]:
    found: list[dict[str, Value]] = []
    for topic in workshop_topics.listed(tx, accounts.enabled()):
        if not isinstance(topic, dict):
            raise Broken("topics: тема не запис")
        found.append(topic)
    return found


def _code(topic: Mapping[str, Value]) -> str:
    code = topic.get("code")
    if not isinstance(code, Code):
        raise Broken("topics: код не Code")
    return code.value


def _label(topic: Mapping[str, Value]) -> Label:
    label = topic.get("label")
    if not isinstance(label, Label):
        raise Broken("topics: назва не Label")
    return label


def _num(value: object) -> Num:
    if not isinstance(value, Num):
        raise Broken("ideas: число не Num")
    return value


def _line(topic: Mapping[str, Value]) -> frame.Word:
    return frame.Word(
        "workshop.topic", topic=_label(topic), ideas=_num(topic.get("ideas")), voting=_num(topic.get("voting"))
    )


def starts(tx: Connection) -> list[tuple[str, str]]:
    """Шлях і `<h1>` Майстерні й сторінок тем (для `llms.txt`)."""
    found = [(frame.WORKSHOP_PATH, frame.Word("workshop.heading").text)]
    found += [(topic_path(_code(topic)), _label(topic).value) for topic in _topics(tx)]
    return found


def paths(tx: Connection) -> dict[str, str]:
    """Код теми → шлях її сторінки, у порядку `topics`."""
    return {_code(topic): topic_path(_code(topic)) for topic in _topics(tx)}


def _page(path: str, title: frame.Title, body: list[str], head: str, lastmod: date) -> Page:
    document = frame.document(
        title, "\n".join(body) + "\n", index=True, head=frame.canonical(path) + head, path=path
    )
    return Page(path, document.encode("utf-8"), (), INDEX, lastmod)


def _decisions(tx: Connection) -> list[tuple[int, str, date, str]]:
    """Останні рішення: номер ідеї, тип, день (UTC) і тема."""
    rows = tx.execute(
        "SELECT d.idea, d.type, d.at, i.topic FROM decision d JOIN idea i ON i.number = d.idea"
        " ORDER BY d.at DESC, d.idea DESC LIMIT %s",
        (WORKSHOP_DECISIONS,),
    ).fetchall()
    found: list[tuple[int, str, date, str]] = []
    for idea, kind, at, topic in rows:
        if not isinstance(idea, int) or not isinstance(at, datetime) or not isinstance(topic, str):
            raise Broken("pub.decision: рядок не того виду")
        found.append((idea, ACCEPTED if kind == "idea.accepted" else DECLINED, at.astimezone(UTC).date(), topic))
    return found


def _hub(topics: list[dict[str, Value]], decisions: list[tuple[int, str, date, str]], lastmod: date) -> Page:
    trail, head = frame.crumbs([(frame.Word("crumb.home"), frame.HOME_PATH), (frame.Word("workshop.heading"), None)])
    lines = [
        trail,
        f"<h1>{frame.word('workshop.heading')}</h1>",
        f"<p>{frame.word('workshop.lead')}</p>",
        f"<p>{frame.word('stats.as_of', date=Day(lastmod))}</p>",
        "<ul>",
        *(f"<li>{frame.link(topic_path(_code(topic)), frame.shown(_line(topic)))}</li>" for topic in topics),
        "</ul>",
    ]
    if decisions:
        lines += [f"<h2>{frame.word('workshop.decisions')}</h2>", "<ul>"]
        for idea, state, day, topic in decisions:
            number = Num(idea, 1, workshop_ideas.NUMBER_HI)
            target = f"{topic_path(topic)}#idea-{idea}"
            lines.append(
                f"<li>{frame.link(target, frame.word('idea.heading', n=number))}"
                f"<br>{frame.word(f'idea.{state}', date=Day(day))}</li>"
            )
        lines.append("</ul>")
    lines += [f"<p>{frame.word('workshop.ask')}</p>", f"<p>{frame.link(frame.JOIN_PATH, frame.word('nav.join'))}</p>"]
    title = frame.Title(frame.Word("workshop.heading").text, frame.Word("workshop.lead").text)
    return _page(frame.WORKSHOP_PATH, title, lines, head, lastmod)


def hub(tx: Connection, day: date, lastmods: Mapping[str, tuple[date, str]]) -> Page:
    """`/workshop` зі знімка `pub`."""
    topics = _topics(tx)
    decisions = _decisions(tx)
    return dated(frame.WORKSHOP_PATH, lambda lastmod: _hub(topics, decisions, lastmod), day, lastmods)


def _listed(tx: Connection, code: str, state: str) -> list[dict[str, Value]]:
    """Усі ідеї теми в стані — сторінки `ideas` (`workshop/ideas.py: listed`) одна за одною; збій Cloud Storage —
    `StorageFailed`."""
    found: list[dict[str, Value]] = []
    before: int | None = None
    while True:
        answer = workshop_ideas.listed(tx, code, state, before)
        if isinstance(answer, Refusal):
            raise StorageFailed("ideas: тексти не прочитано")
        for idea in answer.ideas:
            if not isinstance(idea, dict):
                raise Broken("ideas: ідея не запис")
            found.append(idea)
        if answer.last is None:
            return found
        before = answer.last


def _votes(idea: Mapping[str, Value]) -> str:
    votes = idea.get("votes")
    if not isinstance(votes, dict):
        raise Broken("ideas: голоси не запис")
    places: dict[str, frame.Shown] = {}
    for side in workshop_ideas.SIDES:
        counted = votes.get(side)
        if not isinstance(counted, dict):
            raise Broken("ideas: голоси не запис")
        places[f"{side}_people"] = _num(counted.get("humans"))
        places[f"{side}_agents"] = _num(counted.get("agents"))
    return frame.word("idea.votes", **places)


def _state(state: str, number: int, until: Mapping[int, datetime], decided: Mapping[int, date], now: datetime) -> str:
    if state == "voting":
        end = until.get(number)
        if end is not None and end > now:
            return frame.word("idea.voting_until", date=Day(end.astimezone(UTC).date()))
        return frame.word("idea.voting_closed")
    if state in (ACCEPTED, DECLINED) and number in decided:
        return frame.word(f"idea.{state}", date=Day(decided[number]))
    return frame.word("idea.open")


def _arguments(idea: Mapping[str, Value]) -> dict[str, list[MemberText]]:
    found: dict[str, list[MemberText]] = {side: [] for side in workshop_ideas.SIDES}
    listed = idea.get("arguments", ())
    if not isinstance(listed, tuple):
        raise Broken("ideas: аргументи не список")
    for argument in listed:
        if not isinstance(argument, dict):
            raise Broken("ideas: аргумент не запис")
        side, text = argument.get("side"), argument.get("member_text")
        if not isinstance(side, Code) or side.value not in found or not isinstance(text, MemberText):
            raise Broken("ideas: аргумент не того виду")
        found[side.value].append(text)
    return found


def _article(
    idea: Mapping[str, Value], until: Mapping[int, datetime], decided: Mapping[int, date], now: datetime
) -> list[str]:
    number = _num(idea.get("idea"))
    state = idea.get("state")
    if not isinstance(state, Code):
        raise Broken("ideas: стан не Code")
    lines = [f'<article id="idea-{number.value}">', f"<h3>{frame.word('idea.heading', n=number)}</h3>"]
    text = idea.get("member_text")
    lines.append(html.member(text) if isinstance(text, MemberText) else f"<p>{frame.word('idea.erased')}</p>")
    version_of = idea.get("version_of")
    if version_of is not None:
        lines.append(f"<p>{frame.word('idea.version_of', n=_num(version_of))}</p>")
    combines = idea.get("combines")
    if isinstance(combines, tuple) and len(combines) == 2:
        lines.append(f"<p>{frame.word('idea.combines', a=_num(combines[0]), b=_num(combines[1]))}</p>")
    lines += [f"<p>{_state(state.value, number.value, until, decided, now)}</p>", f"<p>{_votes(idea)}</p>"]
    for side, texts in _arguments(idea).items():
        if texts:
            lines.append(f"<h4>{frame.word(f'idea.{side}')}</h4>")
            lines += [html.member(argument) for argument in texts]
    lines.append("</article>")
    return lines


def _pager(code: str, number: int, total: int) -> list[str]:
    """Посилання на сусідні сторінки теми (картка 76); сторінка одна — нічого."""
    if total == 1:
        return []
    lines = [f'<nav aria-label="{frame.word("workshop.pages")}">', "<ul>"]
    if number > 1:
        lines.append(f"<li>{frame.link(topic_path(code, number - 1), frame.word('workshop.previous'))}</li>")
    if number < total:
        lines.append(f"<li>{frame.link(topic_path(code, number + 1), frame.word('workshop.next'))}</li>")
    return [*lines, "</ul>", "</nav>"]


def _topic_pages(tx: Connection, topic: Mapping[str, Value], now: datetime, lastmod: date) -> list[Page]:
    """Сторінки теми: ідеї за станами (`STATE_ORDER`), по `SEARCH_PAGE` на сторінку (картка 76)."""
    code, label = _code(topic), _label(topic)
    by_state = {state: _listed(tx, code, state) for state in STATE_ORDER}
    numbers = [_num(idea.get("idea")).value for listed in by_state.values() for idea in listed]
    until: dict[int, datetime] = {}
    decided: dict[int, date] = {}
    for number, end in tx.execute(
        "SELECT number, voting_until FROM idea WHERE number = ANY(%s) AND voting_until IS NOT NULL", (numbers,)
    ).fetchall():
        if isinstance(number, int) and isinstance(end, datetime):
            until[number] = end
    for number, at in tx.execute(
        "SELECT idea, max(at) FROM decision WHERE idea = ANY(%s) GROUP BY idea", (numbers,)
    ).fetchall():
        if isinstance(number, int) and isinstance(at, datetime):
            decided[number] = at.astimezone(UTC).date()
    far = datetime.max.replace(tzinfo=UTC)
    by_state["voting"].sort(key=lambda idea: until.get(_num(idea.get("idea")).value, far))
    ordered = [idea for state in STATE_ORDER for idea in by_state[state]]
    chunks = [ordered[at : at + SEARCH_PAGE] for at in range(0, len(ordered), SEARCH_PAGE)] or [[]]
    trail, head = frame.crumbs(
        [
            (frame.Word("crumb.home"), frame.HOME_PATH),
            (frame.Word("workshop.heading"), frame.WORKSHOP_PATH),
            (label, None),
        ]
    )
    line = _line(topic)
    pages: list[Page] = []
    for number, chunk in enumerate(chunks, start=1):
        path = topic_path(code, number)
        lines = [trail, f"<h1>{frame.shown(label)}</h1>", f"<p>{frame.shown(line)}</p>"]
        lines.append(f"<h2>{frame.word('workshop.ideas')}</h2>")
        if chunk:
            lines.append(frame.notice())
            for idea in chunk:
                lines += _article(idea, until, decided, now)
        else:
            lines.append(f"<p>{frame.word('workshop.empty')}</p>")
        lines += _pager(code, number, len(chunks))
        lines += [
            f"<p>{frame.word('workshop.ask')}</p>",
            f"<p>{frame.link(frame.JOIN_PATH, frame.word('nav.join'))}</p>",
        ]
        title = label.value if number == 1 else frame.Word("workshop.page", topic=label, n=Num(number, 1, COUNT_HI)).text
        pages.append(_page(path, frame.Title(title, line.text), lines, head, lastmod))
    return pages


def topic_pages(
    tx: Connection, topics: Iterable[str], day: date, lastmods: Mapping[str, tuple[date, str]]
) -> list[Page]:
    """Усі сторінки тем `topics` (коди), що є в `pub.topic`, у порядку `topics`. Збій Cloud Storage — `StorageFailed`."""
    wanted = set(topics)
    row = tx.execute("SELECT now()").fetchone()
    now = row[0] if row is not None and isinstance(row[0], datetime) else datetime.now(UTC)
    found: list[Page] = []
    for topic in _topics(tx):
        code = _code(topic)
        if code not in wanted:
            continue
        # У байтах сторінки теми дати запуску немає: складено раз, lastmod — викладений, коли hash той самий.
        for page in _topic_pages(tx, topic, now, day):
            known = lastmods.get(page.path)
            if known is not None and known[1] == page.hash:
                page = Page(page.path, page.body, page.cards, page.robots, known[0])
            found.append(page)
    return found
