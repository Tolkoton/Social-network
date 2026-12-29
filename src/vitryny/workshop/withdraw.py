"""Зняття ідеї Майстерні від імені вітрини, що її додала (картка 76): так canary знімає свої ідеї наприкінці прогону
(`ops/canary.py: _unadd`), як знімає свої картки. Tool для цього немає.

`withdraw(tx, showcase, idea)` — в одній транзакції того, хто її відкрив. Ідея — рядок під `FOR UPDATE`. Немає —
`absence`, `idea`; ідея іншої вітрини — `ownership`, `idea`; не `open` — `state`, `idea`; ці відмови нічого не пишуть.
Тоді стан об'єкта ідеї в колекції Майстерні (`retrieval.set_state`, як `decide.py`) — до запису в базу й до замка
журналу; збій Google — `RetrievalFailed`. Далі стан `withdrawn` і подія `idea.withdrawn`: showcase — автор; codes —
тема; nums — `idea`. Рядок, текст, голоси й аргументи лишаються (DELETE немає); `ideas`, сайт і `topics` знятої ідеї
не показують і не рахують.
"""

import psycopg

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num
from vitryny.retrieval import collections as retrieval
from vitryny.workshop.ideas import COLLECTION, NUMBER_HI, OPEN, WITHDRAWN

Connection = psycopg.Connection[tuple[object, ...]]

IDEA = "idea"


def withdraw(tx: Connection, showcase: Id, number: int) -> Code | Refusal:
    """Зняти ідею `number` вітрини `showcase`: тема ідеї чи відмова з полем `idea` (див. опис модуля)."""
    row = tx.execute("SELECT showcase, state, topic FROM idea WHERE number = %s FOR UPDATE", (number,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, IDEA)
    owner, state, topic = row
    if owner != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, IDEA)
    if state != OPEN:
        return Refusal(ErrorCode.STATE, IDEA)
    retrieval.set_state(COLLECTION, str(number), WITHDRAWN)
    tx.execute("UPDATE idea SET state = %s WHERE number = %s", (WITHDRAWN, number))
    code = Code(str(topic))
    append(tx, EventType.IDEA_WITHDRAWN, showcase=showcase, codes=(code,), nums={"idea": Num(number, 1, NUMBER_HI)})
    return code
