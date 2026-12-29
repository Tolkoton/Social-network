"""Рішення оператора про ідею Майстерні (картка 35; Docs/architecture.md, «Голоси»: голосування — порада операторові).

`accept` і `decline` — `vn ideas accept|decline N`, кожне в одній транзакції `vn`. Ідея — рядок під `FOR UPDATE`,
тож два рішення однієї ідеї йдуть по черзі. Немає ідеї — `absence`, `idea`; ідея вже `accepted` чи `declined` (чи
знята, `withdrawn`, картка 76) — `state`, `idea`; ці відмови нічого не пишуть. Тоді стан об'єкта ідеї в колекції Майстерні (`retrieval.set_state`,
картка 34) — до запису в базу й до замка журналу; об'єкта немає (ідея до картки 34) — рішення однаково йде; збій
Google — `RetrievalFailed`, транзакцію відкочує той, хто її відкрив. Далі стан ідеї й подія `idea.accepted` чи
`idea.declined`: codes — тема; nums — `idea`.

Налаштувань рішення не міняє: важелів немає (картка 73), і ідея, навіть давня з `lever`, стає `accepted` без зміни
чисел; зміну, яку прийняла Майстерня, робить нова картка (сталі — `settings/start.py`). Нову тему пропонують ідеєю
в темі `w.showcases`; після `accept` оператор додає її рядком у `TOPICS` у `settings/start.py` лише з назвою від
власника (English — на сервер) і робить `vn db migrate` (засів, `workshop/topics.py: seed`); окремої команди немає.
Балів внеску немає (картка 73).
"""

from dataclasses import dataclass

import psycopg

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Num
from vitryny.retrieval import collections as retrieval
from vitryny.workshop.ideas import COLLECTION, NUMBER_HI, WITHDRAWN

Connection = psycopg.Connection[tuple[object, ...]]

ACCEPTED = "accepted"
DECLINED = "declined"
DECIDED = (ACCEPTED, DECLINED)  # стани, після яких рішення вже немає
IDEA = "idea"
NEW_TOPIC = "w.showcases"  # тема, у якій пропонують нові теми Майстерні


@dataclass(frozen=True)
class Decided:
    """Рішення: номер ідеї, її тема, новий стан і чи був об'єкт ідеї в колекції Майстерні."""

    idea: int
    topic: str
    state: str
    collection: bool


def _decide(tx: Connection, number: int, state: str, event: EventType) -> Decided | Refusal:
    row = tx.execute("SELECT state, topic FROM idea WHERE number = %s FOR UPDATE", (number,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, IDEA)
    if str(row[0]) in (*DECIDED, WITHDRAWN):
        return Refusal(ErrorCode.STATE, IDEA)
    topic = Code(str(row[1]))
    found = retrieval.set_state(COLLECTION, str(number), state)
    tx.execute("UPDATE idea SET state = %s WHERE number = %s", (state, number))
    append(tx, event, codes=(topic,), nums={"idea": Num(number, 1, NUMBER_HI)})
    return Decided(number, topic.value, state, found)


def accept(tx: Connection, number: int) -> Decided | Refusal:
    """Прийняти ідею `number`: стан `accepted` чи відмова з полем `idea`."""
    return _decide(tx, number, ACCEPTED, EventType.IDEA_ACCEPTED)


def decline(tx: Connection, number: int) -> Decided | Refusal:
    """Відхилити ідею `number`: як `accept`, стан `declined`."""
    return _decide(tx, number, DECLINED, EventType.IDEA_DECLINED)
