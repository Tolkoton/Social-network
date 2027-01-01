"""Довіра (картка 55; Docs/architecture.md, «Як рахується репутація»): одне ціле на людину (a-), спільне для всіх її
карток.

Правило (власник 2026-12-28, Docs/answers.md):
- довіру має вітрина з підключеним акаунтом (картка 74, `account_link`; лише `TRUST_PROVIDERS` — Google лише для
  входу й довіри не дає, картка 84: власник 2027-01-01 «Залишаю поки що так, як є.»), а також вітрина, якій потиснув руку чи
  поставив лайк той, хто вже має довіру; ланцюжок рахується, доки нові вітрини перестануть додаватися;
- бал = `REP_ACCOUNT` × підключені акаунти + `REP_HANDSHAKE` × рукостискання з тими, хто має довіру + `REP_LIKE` ×
  лайки від тих, хто має довіру; рукостискання й лайки від тих, у кого довіри немає, дають 0.
Рівнів, згасання, штрафів і кореня немає: ніхто, власник теж, не є джерелом довіри. Як правило покращувати — питання
спільноті в темі «Репутація» (`workshop/topics.py`); прийнята зміна — нова картка.

`compute(accounts, handshakes, likes)` — саме правило, без бази: `accounts` — a- → скільки підключено; `handshakes` —
пари a- підтвердженого знайомства (запит `confirmed`, картка 54), кожне знайомство — раз; `likes` — (хто, кому).
Повертає бал кожної a-, що є у входах (0 — теж). Його ж кличе `ops/replay.py` на даних журналу.

`inputs(tx)` — входи з бази: `account_link` (сервіси `TRUST_PROVIDERS`), запити `confirmed` і лайки `confirmation` (лише в `confirmed`); вітрини
не `active` (видалені, картка 56) не рахуються й довіри не передають.

`write(tx)` — у транзакції нічної роботи (`jobs/night.py`): бал кожній вітрині `active` (немає у входах — 0), подія
`trust.computed` (showcase немає; nums — `showcases`, скільки вітрин; `nonzero`, скільки з балом понад 0), тоді
таблиця `trust`: рядок пишеться лише там, де бал інший чи рядка ще немає, з `at` цієї події (з нього `pub.change`
перескладає сторінки карток цієї вітрини); рядки вітрин не `active` стерто.

`value(conn, showcase)` — бал вітрини з `trust`; рядка немає (вітрина новіша за останню ніч) — 0.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

import psycopg

from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.values import Id, Num
from vitryny.settings.start import REP_ACCOUNT, REP_HANDSHAKE, REP_LIKE

Connection = psycopg.Connection[tuple[object, ...]]

ACTIVE = "active"  # стан вітрини, що рахується (`showcase.state`)
CONFIRMED = "confirmed"  # стан запиту з рукостисканням (`meet/confirm.py: CONFIRMED`)
COUNT_HI = 2**31 - 1
TRUST_HI = 2**31 - 1  # `trust.value` — integer бази
# Сервіси `account_link`, що дають довіру (як `auth/accounts.py: TRUST_PROVIDERS`; rep не імпортує auth). Google — ні.
TRUST_PROVIDERS = ("github", "linkedin", "facebook", "instagram")


class Broken(Exception):
    """Рядок `account_link`, `request`, `confirmation`, `event` чи `trust` не того виду. Текст без значень."""


@dataclass(frozen=True)
class Inputs:
    accounts: dict[str, int]
    handshakes: list[tuple[str, str]]
    likes: list[tuple[str, str]]


@dataclass(frozen=True)
class Counts:
    """Числа `trust.computed`: `showcases` — вітрини `active`, `nonzero` — з них з балом понад 0."""

    showcases: int
    nonzero: int

    def nums(self) -> dict[str, Num]:
        return {"showcases": Num(self.showcases, 0, COUNT_HI), "nonzero": Num(self.nonzero, 0, COUNT_HI)}


def compute(
    accounts: Mapping[str, int], handshakes: Iterable[tuple[str, str]], likes: Iterable[tuple[str, str]]
) -> dict[str, int]:
    """Бал кожної a- з входів за правилом (див. опис модуля)."""
    pairs = list(handshakes)
    given = list(likes)
    passes: defaultdict[str, set[str]] = defaultdict(set)  # від кого довіра йде до кого
    for one, other in pairs:
        passes[one].add(other)
        passes[other].add(one)
    for liker, liked in given:
        passes[liker].add(liked)
    trusted = {showcase for showcase, count in accounts.items() if count > 0}
    queue = list(trusted)
    while queue:
        for other in passes[queue.pop()]:
            if other not in trusted:
                trusted.add(other)
                queue.append(other)
    score = {showcase: 0 for showcase in {*accounts, *passes}}
    for showcase, count in accounts.items():
        score[showcase] += REP_ACCOUNT * count
    for one, other in pairs:
        if other in trusted:
            score[one] += REP_HANDSHAKE
        if one in trusted:
            score[other] += REP_HANDSHAKE
    for liker, liked in given:
        if liker in trusted:
            score[liked] += REP_LIKE
    return score


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise Broken("trust: номер вітрини не рядок")
    return value


def inputs(tx: Connection) -> Inputs:
    """Входи `compute` з бази (див. опис модуля)."""
    accounts: dict[str, int] = {}
    for showcase, count in tx.execute(
        "SELECT a.showcase, count(*) FROM account_link a JOIN showcase s ON s.id = a.showcase"
        " WHERE s.state = %s AND a.provider = ANY(%s) GROUP BY a.showcase",
        (ACTIVE, list(TRUST_PROVIDERS)),
    ).fetchall():
        if not isinstance(count, int):
            raise Broken("trust: рядок account_link не того виду")
        accounts[_text(showcase)] = count
    sides = " JOIN showcase f ON f.id = r.from_showcase JOIN showcase t ON t.id = r.to_showcase"
    handshakes = [
        (_text(one), _text(other))
        for one, other in tx.execute(
            "SELECT r.from_showcase, r.to_showcase FROM request r" + sides + " WHERE r.state = %s AND f.state = %s"
            " AND t.state = %s ORDER BY r.id",
            (CONFIRMED, ACTIVE, ACTIVE),
        ).fetchall()
    ]
    likes = [
        (_text(liker), _text(liked))
        for liker, liked in tx.execute(
            "SELECT c.showcase, CASE WHEN c.showcase = r.from_showcase THEN r.to_showcase ELSE r.from_showcase END"
            " FROM confirmation c JOIN request r ON r.id = c.request" + sides + " WHERE c.liked AND r.state = %s"
            " AND f.state = %s AND t.state = %s ORDER BY r.id, c.showcase",
            (CONFIRMED, ACTIVE, ACTIVE),
        ).fetchall()
    ]
    return Inputs(accounts, handshakes, likes)


def write(tx: Connection) -> Counts:
    """Бал усім вітринам `active`, подія `trust.computed` і таблиця `trust` (див. опис модуля)."""
    given = inputs(tx)
    score = compute(given.accounts, given.handshakes, given.likes)
    active = [_text(row[0]) for row in tx.execute("SELECT id FROM showcase WHERE state = %s", (ACTIVE,)).fetchall()]
    values = {showcase: score.get(showcase, 0) for showcase in active}
    current: dict[str, int] = {}
    for showcase, value in tx.execute("SELECT showcase, value FROM trust").fetchall():
        if not isinstance(value, int):
            raise Broken("trust: рядок trust не того виду")
        current[_text(showcase)] = value
    counts = Counts(len(values), sum(1 for value in values.values() if value > 0))
    seq = append(tx, EventType.TRUST_COMPUTED, nums=counts.nums())
    row = tx.execute("SELECT at FROM event WHERE seq = %s", (seq,)).fetchone()
    at = row[0] if row is not None else None
    if not isinstance(at, datetime):
        raise Broken("trust: рядка trust.computed немає")
    gone = sorted(set(current) - set(values))
    if gone:
        tx.execute("DELETE FROM trust WHERE showcase = ANY(%s)", (gone,))
    for showcase, value in sorted(values.items()):
        if current.get(showcase) == value:
            continue
        tx.execute(
            "INSERT INTO trust (showcase, value, at) VALUES (%s, %s, %s)"
            " ON CONFLICT (showcase) DO UPDATE SET value = EXCLUDED.value, at = EXCLUDED.at",
            (showcase, Num(value, 0, TRUST_HI).value, at),
        )
    return counts


def value(conn: Connection, showcase: Id) -> int:
    """Бал вітрини з `trust`; рядка немає — 0."""
    row = conn.execute("SELECT value FROM trust WHERE showcase = %s", (showcase.value,)).fetchone()
    found = row[0] if row is not None else 0
    if not isinstance(found, int):
        raise Broken("trust: рядок trust не того виду")
    return found
