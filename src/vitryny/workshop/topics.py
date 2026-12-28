"""Теми Майстерні й підписки вітрини (картка 26; Docs/flow.md, «Перший візит: Майстерня і підписка»).

`record` — відповідь `topics`: теми з назвами, кількість ідей теми і з них у голосуванні (`workshop/ideas.py:
counts`; голосування відкриє картка 29), важелі теми з чинним значенням і межами (для вибору — `choices`), питання до спільноти, де
воно є, і свої підписки. Коди, назви й числа — лише з `settings`.

`subscribe` замінює підписки вітрини набором тем (`all` — усі теми, що є зараз: нова тема сама не додається) і пише
`subscription.changed` у тій самій транзакції: showcase, refs — програма з token, codes — новий набір за кодом.
Тема, що лишилася в наборі, свого `at` не міняє.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from vitryny import settings
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.texts import Filled, Fixed
from vitryny.out.values import Code, Id, Num
from vitryny.settings import Connection
from vitryny.workshop import ideas

ALL = Fixed("subscribe.all").text
FIELD = "topics"
COUNT_HI = 2**31 - 1
# Питання до спільноти, яким відкривається тема (власник 2026-12-28): ключ `out/texts.py` і важіль на кожне місце.
QUESTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "w.reputation": ("topic.question.reputation", {"handshake": "v.rep_handshake", "like": "v.rep_like"}),
}


def codes(tx: Connection) -> tuple[str, ...]:
    """Коди тем, що є зараз, за кодом."""
    return tuple(code.value for code, _ in settings.topics(tx))


def subscribed(tx: Connection, showcase: Id) -> tuple[Code, ...]:
    rows = tx.execute("SELECT topic FROM subscription WHERE showcase = %s ORDER BY topic", (showcase.value,))
    return tuple(Code(str(row[0])) for row in rows.fetchall())


def _lever(shown: settings.Shown) -> Value:
    if isinstance(shown.value, Num):
        lo, hi = shown.value.lo, shown.value.hi
        return {
            "code": shown.code,
            "label": shown.label,
            "value": shown.value,
            "lo": Num(lo, lo, hi),
            "hi": Num(hi, lo, hi),
        }
    return {"code": shown.code, "label": shown.label, "value": shown.value, "choices": shown.choices}


def _question(tx: Connection, topic: str) -> Filled | None:
    found = QUESTIONS.get(topic)
    if found is None:
        return None
    key, places = found
    nums: dict[str, Num] = {}
    for place, lever in places.items():
        current = settings.current(tx, lever)
        if not isinstance(current.value, int) or current.lo is None or current.hi is None:
            raise settings.Broken("topics: важіль питання не число")
        nums[place] = Num(current.value, current.lo, current.hi)
    return Filled(key, nums)


def record(tx: Connection, showcase: Id) -> Value:
    """Відповідь `topics` для вітрини `showcase`."""
    levers = settings.levers(tx)
    counted = ideas.counts(tx)
    topics: list[Value] = []
    for code, label in settings.topics(tx):
        added, voting = counted.get(code.value, (0, 0))
        topic: dict[str, Value] = {
            "code": code,
            "label": label,
            "ideas": Num(added, 0, COUNT_HI),
            "voting": Num(voting, 0, COUNT_HI),
            "levers": tuple(_lever(shown) for shown in levers if shown.topic == code),
        }
        question = _question(tx, code.value)
        if question is not None:
            topic["question"] = question
        topics.append(topic)
    return {"topics": tuple(topics), "subscribed": subscribed(tx, showcase)}


def subscribe(tx: Connection, showcase: Id, client: Id, asked: Sequence[str]) -> Value | Refusal:
    """Новий набір підписок вітрини в транзакції `tx`; відповідь `{"subscribed": …}`.

    Невідомий код, повтор чи `all` разом з іншими — `code`, поле `topics`; нічого не записано.
    """
    tx.execute("SELECT id FROM showcase WHERE id = %s FOR UPDATE", (showcase.value,))
    known = codes(tx)
    if list(asked) == [ALL]:
        chosen = known
    elif len(set(asked)) != len(asked) or any(code not in known for code in asked):
        return Refusal(ErrorCode.CODE, FIELD)
    else:
        chosen = tuple(sorted(asked))
    at = datetime.now(UTC)
    tx.execute(
        "DELETE FROM subscription WHERE showcase = %s AND NOT (topic = ANY(%s))", (showcase.value, list(chosen))
    )
    for code in chosen:
        tx.execute(
            "INSERT INTO subscription (showcase, topic, at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (showcase.value, code, at),
        )
    append(
        tx,
        EventType.SUBSCRIPTION_CHANGED,
        showcase=showcase,
        refs=(client,),
        codes=tuple(Code(code) for code in chosen),
    )
    return {"subscribed": subscribed(tx, showcase)}
