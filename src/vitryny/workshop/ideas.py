"""Ідеї Майстерні — текст автора (картка 28; Docs/architecture.md, «Майстерня»).

`idea_add` — дві транзакції tool (`mcp/ideas.py`). `screen` — тема, зв'язок (версія однієї ідеї або поєднання двох)
і тоді текст через `human/member.py: take` (межа — лише Model Armor). Денної межі й важелів немає (картка 73). Будь-яка
відмова до тексту нічого не пише; відмова Model Armor лишає рядок `human_text` і подію `text.screened` (tool фіксує
транзакцію), ідеї немає. Між транзакціями — `vector`; тоді `add`. Ідея — рядок `idea` у стані `open` і подія `idea.added`: showcase; refs — k- і h-; codes — тема, мова;
nums — `idea`, `version_of`, `combines_1`, `combines_2`. Тексту в журналі немає. Стовпці `idea.lever` і `idea.value`
нові ідеї лишають порожніми: це історія ідей до картки 73.

Схожі ідеї (картка 34): вектор — лише з тексту ідеї, поки він ще в запиті й Model Armor його пропустив (`retrieval`
оригіналів не читає), тож ідеї різними мовами знаходять одна одну. Об'єкт іде в колекцію Майстерні (вид `idea`, мова —
`lang`, стан — стан ідеї); `similar` — ідеї станів `open` і `voting` зі схожістю не нижче `SEARCH_FLOOR`, без самої
ідеї й без номерів, яких у базі немає. Збій Google відкочує другу транзакцію (`fault`, ідеї немає), рядок `human_text`
лишається, як і після відмови Model Armor.

`listed` — сторінка `ideas` (картка 76): до `SEARCH_PAGE` ідей (число власника для видачі), новіші першими, за
бажанням лише теми й стану; `browse` — сам tool з курсором `next`, як у `search` (рядок `idea_page`). Ідей у стані
`withdrawn` (`workshop/withdraw.py`) немає ні там, ні в `counts`. Текст — лише `member_text` (`human/member.py`), поруч — коди
й числа сервера, голоси за й проти, людей і agents окремо (`tally`, картка 29), і аргументи (картка 68):
`arguments` — `{"side", "member_text"}`, старіші першими; аргумент, чий текст уже не читається, пропущено.
Ті самі функції складають Майстерню на відкритому сайті (`jobs/site/workshop.py`, знімок `pub`). `counts` — скільки
ідей і голосувань у кожній темі для `topics`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny.base import ids
from vitryny.human import member
from vitryny.human.storage import StorageFailed
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num, Secret
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.embed import embed
from vitryny.settings.start import SEARCH_FLOOR, SEARCH_PAGE

Connection = psycopg.Connection[tuple[object, ...]]

OPEN = "open"
VOTING = "voting"
STATES = (OPEN, VOTING, "accepted", "declined")  # стани, які показують `ideas` і сайт
WITHDRAWN = "withdrawn"  # знята ідея (картка 76, `workshop/withdraw.py`): її не показують і не рахують
NUMBER_HI = 2**31 - 1  # idea.number — serial
COUNT_HI = 2**31 - 1
PURPOSE = "idea"  # призначення тексту: `human/put.py: PURPOSES`
COLLECTION = "workshop"  # колекція Майстерні: `COLLECTION_PREFIX-workshop`
KIND = "idea"  # вид об'єкта ідеї в колекції
SIMILARITY_HI = 100

TOPIC = "topic"
STATE = "state"
CURSOR = "cursor"
WORDS = "words"
LANG = "lang"
VERSION_OF = "version_of"
COMBINES = "combines"


def _topic(tx: Connection, topic: object) -> Code | None:
    if not isinstance(topic, str):
        return None
    row = tx.execute("SELECT code FROM topic WHERE code = %s", (topic,)).fetchone()
    return None if row is None else Code(str(row[0]))


class Broken(Exception):
    """Рядок `idea` не того виду чи номера немає: у базу писали повз `workshop`. Текст без значень."""


def _exists(tx: Connection, numbers: list[int]) -> bool:
    row = tx.execute("SELECT count(*) FROM idea WHERE number = ANY(%s)", (numbers,)).fetchone()
    return row is not None and row[0] == len(set(numbers))


@dataclass(frozen=True)
class Screened:
    """Ідея, чий текст Model Armor пропустив: усе для рядка `idea`; слова — лише до вектора, далі їх не тримають."""

    topic: Code
    taken: Id
    lang: str
    version_of: int | None
    pair: list[int] | None
    words: str


def screen(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Screened | Refusal:
    """Перша транзакція `idea_add`: тема, зв'язок і текст через Model Armor; відмова — з нашим полем."""
    topic = _topic(tx, arguments.get(TOPIC))
    if topic is None:
        return Refusal(ErrorCode.CODE, TOPIC)
    version_of = arguments.get(VERSION_OF)
    combines = arguments.get(COMBINES)
    if version_of is not None and combines is not None:
        return Refusal(ErrorCode.TYPE, COMBINES)
    if isinstance(version_of, int) and not _exists(tx, [version_of]):
        return Refusal(ErrorCode.ABSENCE, VERSION_OF)
    pair = [item for item in combines if isinstance(item, int)] if isinstance(combines, list) else None
    if pair is not None and not _exists(tx, pair):
        return Refusal(ErrorCode.ABSENCE, COMBINES)
    words, lang = arguments.get(WORDS), arguments.get(LANG)
    if not isinstance(words, str):
        return Refusal(ErrorCode.TYPE, WORDS)
    if not isinstance(lang, str):
        return Refusal(ErrorCode.CODE, LANG)
    taken = member.take(tx, showcase, words, lang, PURPOSE, WORDS)
    if isinstance(taken, Refusal):
        return taken
    return Screened(topic, taken, lang, version_of if isinstance(version_of, int) else None, pair, words)


def vector(screened: Screened) -> list[float]:
    """Вектор ідеї — лише з її тексту; між транзакціями. Збій Google — `RetrievalFailed`."""
    [found] = embed([screened.words])
    return found


def add(tx: Connection, showcase: Id, client: Id, screened: Screened, vector: list[float]) -> Value:
    """Друга транзакція `idea_add`: номер ідеї, об'єкт у колекції Майстерні, схожі ідеї, тоді рядок ідеї й подія
    `idea.added` — замок журналу береться вже після викликів Google. Збій Google — `RetrievalFailed` (транзакцію
    відкочує той, хто її відкрив; об'єкт, що лишився в колекції, `similar` відкине)."""
    # Номер — наперед із послідовності: об'єкт і схожі йдуть до рядка, а рядок і подія — поруч, з тим самим часом.
    row = tx.execute("SELECT nextval(pg_get_serial_sequence('idea', 'number'))").fetchone()
    raw = None if row is None else row[0]
    if not isinstance(raw, int):
        raise Broken("idea_add: номера ідеї немає")
    retrieval.upsert(
        COLLECTION,
        retrieval.Obj(number=str(raw), kind=KIND, languages=(screened.lang,), country="", state=OPEN, vector=vector),
    )
    near = similar(tx, raw, vector)
    tx.execute(
        "INSERT INTO idea (number, showcase, topic, words, version_of, combines, state, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            raw,
            showcase.value,
            screened.topic.value,
            screened.taken.value,
            screened.version_of,
            screened.pair,
            OPEN,
            datetime.now(UTC),
        ),
    )
    number = Num(raw, 1, NUMBER_HI)
    nums: dict[str, Num] = {"idea": number}
    if screened.version_of is not None:
        nums["version_of"] = Num(screened.version_of, 1, NUMBER_HI)
    if screened.pair is not None:
        nums["combines_1"] = Num(screened.pair[0], 1, NUMBER_HI)
        nums["combines_2"] = Num(screened.pair[1], 1, NUMBER_HI)
    append(
        tx,
        EventType.IDEA_ADDED,
        showcase=showcase,
        refs=(client, screened.taken),
        codes=(screened.topic, Code(screened.lang)),
        nums=nums,
    )
    return {"idea": number, "state": Code(OPEN), "similar": near}


def similar(tx: Connection, number: int, vector: list[float]) -> tuple[Value, ...]:
    """Ідеї `open` і `voting`, схожі на `vector` не нижче `SEARCH_FLOOR`, без `number` і без номерів, яких у базі
    немає (об'єкт лишився після збою): `{"idea": N, "similarity": 0–100}`, найближчі першими."""
    near = retrieval.query(COLLECTION, {"kind": KIND, "state": [OPEN, VOTING]}, vector, SEARCH_FLOOR)
    found = {int(n): s for n, s in near if s is not None and n.isascii() and n.isdigit() and int(n) != number}
    rows = tx.execute(
        "SELECT number FROM idea WHERE number = ANY(%s) AND state = ANY(%s)", (list(found), [OPEN, VOTING])
    ).fetchall()
    kept = {int(r[0]) for r in rows if isinstance(r[0], int)}
    return tuple(
        {"idea": Num(n, 1, NUMBER_HI), "similarity": Num(s, 0, SIMILARITY_HI)}
        for n, s in sorted(found.items(), key=lambda item: -item[1])
        if n in kept
    )


FOR, AGAINST = "for", "against"
SIDES = (FOR, AGAINST)
HUMAN, AGENT = "human", "agent"
BY = (HUMAN, AGENT)


def tally(tx: Connection, numbers: list[int]) -> dict[int, Value]:
    """Голоси кожної ідеї з `numbers`: `{"for": {"humans": n, "agents": n}, "against": {…}}` (картка 29); ідея без
    голосів — нулі."""
    counted: dict[tuple[int, str, str], int] = {}
    rows = tx.execute(
        "SELECT idea, side, by, count(*) FROM vote WHERE idea = ANY(%s) GROUP BY idea, side, by", (numbers,)
    ).fetchall()
    for idea, side, by, count in rows:
        if isinstance(idea, int) and isinstance(side, str) and isinstance(by, str) and isinstance(count, int):
            counted[(idea, side, by)] = count
    return {
        number: {
            side: {
                "humans": Num(counted.get((number, side, HUMAN), 0), 0, COUNT_HI),
                "agents": Num(counted.get((number, side, AGENT), 0), 0, COUNT_HI),
            }
            for side in SIDES
        }
        for number in numbers
    }


@dataclass(frozen=True)
class Listed:
    """Сторінка `ideas`: до `SEARCH_PAGE` ідей, новіші першими; `last` — номер останньої з них, коли далі є ще,
    інакше None."""

    ideas: tuple[Value, ...]
    last: int | None


def listed(tx: Connection, topic: str | None, state: str | None, before: int | None = None) -> Listed | Refusal:
    """Сторінка `ideas`: до `SEARCH_PAGE` ідей теми `topic` у стані `state` (None — усі теми; усі `STATES`), з
    номерами, меншими за `before` (None — від найновішої), новіші першими. Невідома тема — `code`, `topic`;
    невідомий стан — `code`, `state`; збій Cloud Storage — `fault`. Текст, якого вже не прочитати (стертий), —
    ідея без `member_text`. Тексти читаються лише для ідей сторінки."""
    if topic is not None and _topic(tx, topic) is None:
        return Refusal(ErrorCode.CODE, TOPIC)
    if state is not None and state not in STATES:
        return Refusal(ErrorCode.CODE, STATE)
    sql = "SELECT number, topic, words, version_of, combines, state FROM idea WHERE state = ANY(%s)"
    params: list[object] = [list(STATES) if state is None else [state]]
    if topic is not None:
        sql += " AND topic = %s"
        params.append(topic)
    if before is not None:
        sql += " AND number < %s"
        params.append(before)
    sql += " ORDER BY number DESC LIMIT %s"
    params.append(SEARCH_PAGE + 1)
    found = tx.execute(sql, params).fetchall()
    rows = found[:SEARCH_PAGE]
    votes = tally(tx, [int(row[0]) for row in rows if isinstance(row[0], int)])
    ideas: list[Value] = []
    for number, code, words, version_of, combines, idea_state in rows:
        if not isinstance(number, int) or not isinstance(words, str):
            raise Broken("ideas: рядок idea не того виду")
        idea: dict[str, Value] = {"idea": Num(number, 1, NUMBER_HI), "topic": Code(str(code))}
        try:
            idea["member_text"] = member.member_text(tx, Id("h", words))
        except member.Unreadable:
            pass
        except StorageFailed:
            return Refusal(ErrorCode.FAULT)
        if isinstance(version_of, int):
            idea["version_of"] = Num(version_of, 1, NUMBER_HI)
        if isinstance(combines, list):
            idea["combines"] = tuple(Num(int(item), 1, NUMBER_HI) for item in combines)
        idea["state"] = Code(str(idea_state))
        idea["votes"] = votes[number]
        try:
            idea["arguments"] = arguments(tx, number)
        except StorageFailed:
            return Refusal(ErrorCode.FAULT)
        ideas.append(idea)
    last = rows[-1][0] if len(found) > SEARCH_PAGE else None
    return Listed(tuple(ideas), last if isinstance(last, int) else None)


def browse(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Відповідь `ideas` (картка 76): `{"ideas", "next"}`. Без `cursor` — перша сторінка з відбором `topic` і
    `state` (обидва за бажанням); `cursor` — `next` попередньої сторінки, лише сам (з `topic` чи `state` — `type`
    того поля); чужий чи невідомий — `absence`, `cursor`. Далі є ще — рядок `idea_page` (sha256 курсора, вітрина,
    відбір і номер останньої ідеї), а `next` — `Secret`; інакше `next` null."""
    if CURSOR in arguments:
        for extra in (TOPIC, STATE):
            if extra in arguments:
                return Refusal(ErrorCode.TYPE, extra)
        given = arguments.get(CURSOR)
        if not isinstance(given, str):
            return Refusal(ErrorCode.TYPE, CURSOR)
        try:
            secret = Secret(given)
        except ValueError:
            return Refusal(ErrorCode.ABSENCE, CURSOR)
        row = tx.execute(
            "SELECT topic, state, before FROM idea_page WHERE hash = %s AND showcase = %s",
            (ids.digest(secret.value), showcase.value),
        ).fetchone()
        if row is None:
            return Refusal(ErrorCode.ABSENCE, CURSOR)
        topic, state, before = row
        if not isinstance(before, int):
            raise Broken("ideas: рядок idea_page не того виду")
        page = listed(tx, None if topic is None else str(topic), None if state is None else str(state), before)
    else:
        topic, state = arguments.get(TOPIC), arguments.get(STATE)
        if topic is not None and not isinstance(topic, str):
            return Refusal(ErrorCode.TYPE, TOPIC)
        if state is not None and not isinstance(state, str):
            return Refusal(ErrorCode.TYPE, STATE)
        page = listed(tx, topic, state)
    if isinstance(page, Refusal):
        return page
    following: Secret | None = None
    if page.last is not None:
        following = Secret(ids.secret())
        tx.execute(
            "INSERT INTO idea_page (hash, showcase, topic, state, before, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
            (ids.digest(following.value), showcase.value, topic, state, page.last, datetime.now(UTC)),
        )
    return {"ideas": page.ideas, "next": following}


def arguments(tx: Connection, number: int) -> tuple[Value, ...]:
    """Аргументи ідеї `number`, старіші першими: `{"side": for|against, "member_text": …}`; текст, якого вже не
    прочитати, — пропущено. Збій Cloud Storage — `StorageFailed`."""
    rows = tx.execute(
        "SELECT side, words FROM argument WHERE idea = %s ORDER BY at, showcase, side", (number,)
    ).fetchall()
    found: list[Value] = []
    for side, words in rows:
        if side not in SIDES or not isinstance(words, str):
            raise Broken("ideas: рядок argument не того виду")
        try:
            text = member.member_text(tx, Id("h", words))
        except member.Unreadable:
            continue
        found.append({"side": Code(str(side)), "member_text": text})
    return tuple(found)


def counts(tx: Connection) -> dict[str, tuple[int, int]]:
    """Тема → (скільки ідей, скільки з них у голосуванні); знятих (`withdrawn`) не рахує."""
    rows = tx.execute(
        "SELECT topic, count(*), count(*) FILTER (WHERE state = %s) FROM idea WHERE state <> %s GROUP BY topic",
        (VOTING, WITHDRAWN),
    )
    found: dict[str, tuple[int, int]] = {}
    for topic, ideas, voting in rows.fetchall():
        if isinstance(topic, str) and isinstance(ideas, int) and isinstance(voting, int):
            found[topic] = (ideas, voting)
    return found
