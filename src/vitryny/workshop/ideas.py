"""Ідеї Майстерні — текст автора (картка 28; Docs/architecture.md, «Майстерня»).

`add` — `idea_add` у транзакції tool: тема, за бажанням важіль цієї теми з числом у `lo..hi` чи кодом вибору, зв'язок
(версія однієї ідеї або поєднання двох), ліміт `ideas` (`settings/limits.py: spend`) і лише тоді текст через
`human/member.py: take` (межа — чинне `v.idea_chars`, Model Armor). Будь-яка відмова до тексту нічого не пише;
відмова Model Armor лишає рядок `human_text` і подію `text.screened` (tool фіксує транзакцію), ідеї немає.
Ідея — рядок `idea` у стані `open` і подія `idea.added`: showcase; refs — k- і h-; codes — тема, мова, коли є —
важіль і код вибору; nums — `idea`, `value` (для числа), `version_of`, `combines_1`, `combines_2`. Тексту в журналі
немає.

`listed` — `ideas`: ідеї теми в стані, новіші першими; текст — лише `member_text` (`human/member.py`), поруч — коди
й числа сервера; голоси — 0, доки картка 29 не дасть `vote`. `counts` — скільки ідей і голосувань у кожній темі для
`topics`.
"""

from collections.abc import Mapping
from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from vitryny import settings
from vitryny.human import member
from vitryny.human.storage import StorageFailed
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num
from vitryny.settings import Connection, limits
from vitryny.settings.start import NUMBER

OPEN = "open"
VOTING = "voting"
STATES = (OPEN, VOTING, "accepted", "declined")
NUMBER_HI = 2**31 - 1  # idea.number — serial
COUNT_HI = 2**31 - 1
PURPOSE = "idea"  # призначення тексту: `settings/start.py: TEXT_CHARS`
CHARS = "v.idea_chars"
LIMIT = "ideas"

TOPIC = "topic"
WORDS = "words"
LANG = "lang"
LEVER = "lever"
VALUE = "value"
VERSION_OF = "version_of"
COMBINES = "combines"


def _topic(tx: Connection, topic: object) -> Code | None:
    if not isinstance(topic, str):
        return None
    row = tx.execute("SELECT code FROM topic WHERE code = %s", (topic,)).fetchone()
    return None if row is None else Code(str(row[0]))


def _lever(tx: Connection, topic: Code, lever: object, value: object) -> tuple[settings.Current, int | str] | Refusal:
    """Важіль цієї теми і значення в його межах чи з його виборів."""
    try:
        found = settings.current(tx, lever)
    except settings.Refused:
        return Refusal(ErrorCode.CODE, LEVER)
    if found.topic != topic.value:
        return Refusal(ErrorCode.CODE, LEVER)
    if found.kind == NUMBER:
        if isinstance(value, bool) or not isinstance(value, int):
            return Refusal(ErrorCode.TYPE, VALUE)
        if found.lo is None or found.hi is None or not found.lo <= value <= found.hi:
            return Refusal(ErrorCode.RANGE, VALUE)
        return found, value
    if not isinstance(value, str):
        return Refusal(ErrorCode.TYPE, VALUE)
    if value not in found.choices:
        return Refusal(ErrorCode.CODE, VALUE)
    return found, value


def _exists(tx: Connection, numbers: list[int]) -> bool:
    row = tx.execute("SELECT count(*) FROM idea WHERE number = ANY(%s)", (numbers,)).fetchone()
    return row is not None and row[0] == len(set(numbers))


def add(tx: Connection, showcase: Id, client: Id, arguments: Mapping[str, object]) -> Value | Refusal:
    """Нова ідея вітрини `showcase` у транзакції `tx`: `{"idea": N, "state": "open"}` чи відмова з нашим полем."""
    topic = _topic(tx, arguments.get(TOPIC))
    if topic is None:
        return Refusal(ErrorCode.CODE, TOPIC)
    has_lever, has_value = LEVER in arguments, VALUE in arguments
    if has_lever != has_value:
        return Refusal(ErrorCode.ABSENCE, VALUE if has_lever else LEVER)
    lever: tuple[settings.Current, int | str] | None = None
    if has_lever:
        checked = _lever(tx, topic, arguments.get(LEVER), arguments.get(VALUE))
        if isinstance(checked, Refusal):
            return checked
        lever = checked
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
    try:
        limits.spend(tx, showcase, LIMIT)
        chars = settings.value(tx, CHARS)
    except settings.Refused as refused:
        return refused.refusal
    taken = member.take(tx, showcase, words, lang, PURPOSE, chars, WORDS)
    if isinstance(taken, Refusal):
        return taken
    at = datetime.now(UTC)
    row = tx.execute(
        "INSERT INTO idea (showcase, topic, lever, value, words, version_of, combines, state, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING number",
        (
            showcase.value,
            topic.value,
            None if lever is None else lever[0].code,
            None if lever is None else Jsonb(lever[1]),
            taken.value,
            version_of if isinstance(version_of, int) else None,
            pair,
            OPEN,
            at,
        ),
    ).fetchone()
    if row is None or not isinstance(row[0], int):
        raise settings.Broken("idea_add: номера ідеї немає")
    number = Num(row[0], 1, NUMBER_HI)
    codes = [topic, Code(lang)]
    nums: dict[str, Num] = {"idea": number}
    if lever is not None:
        found, value = lever
        codes.append(Code(found.code))
        if isinstance(value, int) and found.lo is not None and found.hi is not None:
            nums["value"] = Num(value, found.lo, found.hi)
        else:
            codes.append(Code(str(value)))
    if isinstance(version_of, int):
        nums["version_of"] = Num(version_of, 1, NUMBER_HI)
    if pair is not None:
        nums["combines_1"] = Num(pair[0], 1, NUMBER_HI)
        nums["combines_2"] = Num(pair[1], 1, NUMBER_HI)
    append(tx, EventType.IDEA_ADDED, showcase=showcase, refs=(client, taken), codes=tuple(codes), nums=nums)
    return {"idea": number, "state": Code(OPEN)}


def _votes() -> Value:
    zero = Num(0, 0, COUNT_HI)
    return {"humans": {"for": zero, "against": zero}, "agents": {"for": zero, "against": zero}}


def _value(tx: Connection, lever: str, value: object) -> Value:
    """Значення ідеї: число — `Num` у межах важеля (ширших, якщо межі відтоді звузились), вибір — `Code`."""
    if isinstance(value, int) and not isinstance(value, bool):
        found = settings.current(tx, lever)
        lo = min(found.lo if found.lo is not None else value, value)
        hi = max(found.hi if found.hi is not None else value, value)
        return Num(value, lo, hi)
    return Code(str(value))


def listed(tx: Connection, topic: str, state: str) -> Value | Refusal:
    """Відповідь `ideas`: ідеї теми `topic` у стані `state`, новіші першими. Невідома тема — `code`, `topic`;
    невідомий стан — `code`, `state`; збій Cloud Storage — `fault`. Текст, якого вже не прочитати (стертий), —
    ідея без `member_text`."""
    if _topic(tx, topic) is None:
        return Refusal(ErrorCode.CODE, TOPIC)
    if state not in STATES:
        return Refusal(ErrorCode.CODE, "state")
    rows = tx.execute(
        "SELECT number, topic, lever, value, words, version_of, combines, state FROM idea"
        " WHERE topic = %s AND state = %s ORDER BY number DESC",
        (topic, state),
    ).fetchall()
    ideas: list[Value] = []
    for number, code, lever, value, words, version_of, combines, idea_state in rows:
        if not isinstance(number, int) or not isinstance(words, str):
            raise settings.Broken("ideas: рядок idea не того виду")
        idea: dict[str, Value] = {"idea": Num(number, 1, NUMBER_HI), "topic": Code(str(code))}
        try:
            idea["member_text"] = member.member_text(tx, Id("h", words))
        except member.Unreadable:
            pass
        except StorageFailed:
            return Refusal(ErrorCode.FAULT)
        if isinstance(lever, str):
            idea["lever"] = Code(lever)
            idea["value"] = _value(tx, lever, value)
        if isinstance(version_of, int):
            idea["version_of"] = Num(version_of, 1, NUMBER_HI)
        if isinstance(combines, list):
            idea["combines"] = tuple(Num(int(item), 1, NUMBER_HI) for item in combines)
        idea["state"] = Code(str(idea_state))
        idea["votes"] = _votes()
        ideas.append(idea)
    return {"ideas": tuple(ideas)}


def counts(tx: Connection) -> dict[str, tuple[int, int]]:
    """Тема → (скільки ідей, скільки з них у голосуванні)."""
    rows = tx.execute("SELECT topic, count(*), count(*) FILTER (WHERE state = %s) FROM idea GROUP BY topic", (VOTING,))
    found: dict[str, tuple[int, int]] = {}
    for topic, ideas, voting in rows.fetchall():
        if isinstance(topic, str) and isinstance(ideas, int) and isinstance(voting, int):
            found[topic] = (ideas, voting)
    return found
