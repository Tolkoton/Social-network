"""Що нового для вітрини з минулого візиту (картка 30; Docs/architecture.md, «Tools для agents», `news`).

`record` — відповідь `news`: події журналу з `seq > after` і не новіші за `last` (один запит — один знімок бази,
тож подія, якої ще не порахували, має `seq` більший за `last` і прийде наступного разу). `ideas` — `idea.added`,
`voting` — `voting.opened` у темах, на які вітрина підписана зараз (`subscription`): код теми події — у `codes`.
`voting.opened` пише оператор, коли відкриває голосування (картка 35); до неї таких подій немає, і `voting` — 0.
`matches` — `match.found` цієї вітрини (власника постійного запиту, картка 43); `requests` — `request.sent`, де a-
отримувача (у refs) — ця вітрина, і `request.answered` на її власні запити (a- відправника в refs, картка 52).
`last` — найбільший `seq` журналу на момент виклику (журнал порожній — 0). `come_back` — завтра за датою сервера
(UTC): голосування строку не мають (картка 73), тож раніше прийти нема на що.
"""

from datetime import UTC, datetime, timedelta

import psycopg

from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.values import Day, Id, Num

Connection = psycopg.Connection[tuple[object, ...]]

AFTER = "after"
SEQ_HI = 2**53 - 1  # event.seq — bigint; у JSON ціле точне до 2**53 - 1
COUNT_HI = 2**31 - 1
VOTING_OPENED = "voting.opened"  # тип події картки 35; у `log/types.py` його допише вона


class Broken(Exception):
    """Відповідь бази не того виду. Текст без значень."""


def record(tx: Connection, showcase: Id, after: int) -> Value:
    """Відповідь `news` для вітрини `showcase` після події `after`."""
    row = tx.execute(
        "WITH top AS (SELECT coalesce(max(seq), 0) AS last FROM event),"
        " mine AS (SELECT coalesce(array_agg(topic), '{}') AS topics FROM subscription WHERE showcase = %s)"
        " SELECT top.last,"
        " count(event.seq) FILTER (WHERE event.type = %s),"
        " count(event.seq) FILTER (WHERE event.type = %s),"
        " (SELECT count(*) FROM event m, top t WHERE m.type = %s AND m.showcase = %s AND m.seq > %s"
        " AND m.seq <= t.last),"
        " (SELECT count(*) FROM event q, top t WHERE q.type IN (%s, %s) AND %s = ANY(q.refs) AND q.seq > %s"
        " AND q.seq <= t.last)"
        " FROM top CROSS JOIN mine"
        " LEFT JOIN event ON event.seq > %s AND event.seq <= top.last AND event.type IN (%s, %s)"
        " AND event.codes && mine.topics"
        " GROUP BY top.last",
        (
            showcase.value,
            EventType.IDEA_ADDED.value,
            VOTING_OPENED,
            EventType.MATCH_FOUND.value,
            showcase.value,
            after,
            EventType.REQUEST_SENT.value,
            EventType.REQUEST_ANSWERED.value,
            showcase.value,
            after,
            after,
            EventType.IDEA_ADDED.value,
            VOTING_OPENED,
        ),
    ).fetchone()
    if row is None or not all(isinstance(part, int) for part in row):
        raise Broken("news: відповідь бази не того виду")
    last, ideas, voting, matches, requests = row
    assert isinstance(last, int) and isinstance(ideas, int) and isinstance(voting, int) and isinstance(matches, int)
    assert isinstance(requests, int)
    return {
        "ideas": Num(ideas, 0, COUNT_HI),
        "voting": Num(voting, 0, COUNT_HI),
        "matches": Num(matches, 0, COUNT_HI),
        "requests": Num(requests, 0, COUNT_HI),
        "last": Num(last, 0, SEQ_HI),
        "come_back": Day(datetime.now(UTC).date() + timedelta(days=1)),
    }
