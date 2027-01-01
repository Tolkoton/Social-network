"""Теми Майстерні й підписки вітрини (картка 26; Docs/flow.md, «Перший візит: Майстерня і підписка»).

`seed` — засів тем зі `settings/start.py: TOPICS` у таблицю `topic` (кличе `vn db migrate`): відсутні додає, наявним
оновлює назву. `record` — відповідь `topics`: теми з назвами, кількість ідей теми і з них у голосуванні
(`workshop/ideas.py: counts`; голосування відкриє картка 29), питання до спільноти, де воно є, і свої підписки;
`listed` — те саме без підписок (Майстерня на сайті, картка 68). Теми — у порядку `TOPICS` (тема `w.reputation` з
питанням довіри перша, картка 83), теми бази поза `TOPICS` — після, за кодом.
Важелів немає (картка 73): числа питання — сталі `settings/start.py`. Сервіси в питанні довіри — ввімкнені
(`services`, коди `auth/accounts.py: TRUST_PROVIDERS`, що дає `enabled`; Google довіри не дає, картка 84): workshop не імпортує auth, тож їх передає той,
хто кличе (`mcp/topics.py`, `jobs/site/workshop.py`); жодного — текст `topic.question.reputation.closed`.

`subscribe` замінює підписки вітрини набором тем (`all` — усі теми, що є зараз: нова тема сама не додається) і пише
`subscription.changed` у тій самій транзакції: showcase, refs — програма з token, codes — новий набір за кодом.
Тема, що лишилася в наборі, свого `at` не міняє.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import psycopg

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.texts import Filled, Fixed, Names
from vitryny.out.values import Code, Id, Label, Num
from vitryny.settings.start import REP_ACCOUNT, REP_HANDSHAKE, REP_LIKE, TOPICS
from vitryny.workshop import ideas

Connection = psycopg.Connection[tuple[object, ...]]

ALL = Fixed("subscribe.all").text
FIELD = "topics"
COUNT_HI = 2**31 - 1
# Питання до спільноти, яким відкривається тема (власник 2026-12-28): ключ `out/texts.py` і стала на кожне місце.
# Питання довіри ще має місце `services` — ввімкнені сервіси (`_question`).
QUESTIONS: dict[str, tuple[str, dict[str, int]]] = {
    "w.reputation": (
        "topic.question.reputation",
        {"account": REP_ACCOUNT, "handshake": REP_HANDSHAKE, "like": REP_LIKE},
    ),
}
SERVICES_PLACE = "services"
CLOSED = ".closed"  # ключ питання, коли сервісів немає: ключ + CLOSED
SERVICE_KEY = "topic.service."  # назва сервісу в `out/texts.py`: SERVICE_KEY + код


class Broken(Exception):
    """Рядок `topic` не того виду: у базу писали повз засів. Текст без значень."""


def seed(tx: Connection) -> None:
    """Теми зі `settings/start.py: TOPICS` у транзакції `tx`: нові — додати, наявним — оновити назву."""
    for code, label in TOPICS.items():
        tx.execute(
            "INSERT INTO topic (code, label) VALUES (%s, %s) ON CONFLICT (code) DO UPDATE SET label = EXCLUDED.label"
            " WHERE topic.label IS DISTINCT FROM EXCLUDED.label",
            (code, label),
        )


def topics(tx: Connection) -> list[tuple[Code, Label]]:
    """Теми в порядку `TOPICS` (поза ним — після, за кодом): код і наша назва."""
    rows = tx.execute("SELECT code, label FROM topic ORDER BY code").fetchall()
    try:
        found = [(Code(str(code)), Label(str(label))) for code, label in rows]
    except ValueError:
        raise Broken("topics: код чи назва теми не того виду") from None
    order = list(TOPICS)
    return sorted(found, key=lambda topic: order.index(topic[0].value) if topic[0].value in order else len(order))


def codes(tx: Connection) -> tuple[str, ...]:
    """Коди тем, що є зараз, за кодом."""
    return tuple(sorted(code.value for code, _ in topics(tx)))


def subscribed(tx: Connection, showcase: Id) -> tuple[Code, ...]:
    rows = tx.execute("SELECT topic FROM subscription WHERE showcase = %s ORDER BY topic", (showcase.value,))
    return tuple(Code(str(row[0])) for row in rows.fetchall())


def _question(topic: str, services: Sequence[str]) -> Filled | None:
    found = QUESTIONS.get(topic)
    if found is None:
        return None
    key, places = found
    filled: dict[str, Num | Names] = {place: Num(number, number, number) for place, number in places.items()}
    if topic == "w.reputation":
        if not services:
            return Filled(key + CLOSED, filled)
        filled[SERVICES_PLACE] = Names(tuple(SERVICE_KEY + service for service in services))
    return Filled(key, filled)


def record(tx: Connection, showcase: Id, services: Sequence[str]) -> Value:
    """Відповідь `topics` для вітрини `showcase`; `services` — ввімкнені сервіси для питання довіри."""
    return {"topics": listed(tx, services), "subscribed": subscribed(tx, showcase)}


def listed(tx: Connection, services: Sequence[str]) -> tuple[Value, ...]:
    """Теми з числами, як у `topics`, без підписок: їх же показує Майстерня на сайті (картка 68)."""
    counted = ideas.counts(tx)
    found: list[Value] = []
    for code, label in topics(tx):
        added, voting = counted.get(code.value, (0, 0))
        topic: dict[str, Value] = {
            "code": code,
            "label": label,
            "ideas": Num(added, 0, COUNT_HI),
            "voting": Num(voting, 0, COUNT_HI),
        }
        question = _question(code.value, services)
        if question is not None:
            topic["question"] = question
        found.append(topic)
    return tuple(found)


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
