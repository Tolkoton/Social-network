"""Оператор стирає текст ідеї чи аргументу Майстерні (картка 69; Docs/architecture.md, «Видалення, скарги й закон»).

`remove_text(tx, idea, reason, author=None, side=None)` — `vn ideas remove N [--argument a-… --side for|against]
--for illegal|terms|age` в одній транзакції `vn`. Без `author` — текст самої ідеї, з `author` (номер a- автора
аргументу) і `side` — текст його аргументу. Причина не з `REASONS` — `code`, `for`; ідеї немає —
`absence`, `idea`; `author` не номер a-, сторона не `for` чи `against` або такого аргументу немає — `absence` (чи
`code`, `side`), `argument`; текст уже стерто — `state` (поле — `idea` чи `argument`); збій Cloud Storage — `fault`.
Відмови нічого не пишуть. Тоді `human/erase.py: erase` (Cloud Storage, стан `erased`, подія `text.erased`) і подія
`text.removed`: showcase — автор тексту; refs — h-; codes — `removal.<причина>`; nums — `idea`. Ідея, голоси й інші
аргументи лишаються; `ideas` і сайт показують ідею без тексту (`idea.erased`), а стертий аргумент пропускають. Agent
автора причини не бачить: `me` не показує ідей.
"""

from dataclasses import dataclass

import psycopg

from vitryny.base import ids
from vitryny.human.erase import erase
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Id, Num
from vitryny.workshop.ideas import NUMBER_HI

Connection = psycopg.Connection[tuple[object, ...]]

# Ті самі причини й коди, що в `cards/remove.py` (шари `workshop` і `cards` один одного не імпортують).
REASONS = ("illegal", "terms", "age")
FOR = "for"
REMOVAL = "removal"
IDEA = "idea"
ARGUMENT = "argument"
SIDE = "side"
SIDES = ("for", "against")


class Broken(Exception):
    """Рядок `idea` чи `argument` не того виду: у базу писали повз `workshop`. Текст без значень."""


@dataclass(frozen=True)
class Removed:
    """Стертий текст: номер ідеї, автор аргументу і сторона (для тексту ідеї — None), причина, h-."""

    idea: int
    author: Id | None
    side: str | None
    reason: str
    text: Id


def remove_text(
    tx: Connection, idea: int, reason: str, author: str | None = None, side: str | None = None
) -> Removed | Refusal:
    """Стерти текст ідеї `idea` (чи аргументу `author` на боці `side`) з причиною `reason` (див. опис модуля)."""
    if reason not in REASONS:
        return Refusal(ErrorCode.CODE, FOR)
    row = tx.execute("SELECT showcase, words FROM idea WHERE number = %s FOR UPDATE", (idea,)).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, IDEA)
    owner, words = row
    field = IDEA
    shown: Id | None = None
    if author is not None or side is not None:
        field = ARGUMENT
        if side not in SIDES:
            return Refusal(ErrorCode.CODE, SIDE)
        try:
            shown = Id("a", ids.parse("a", author))
        except ValueError:
            return Refusal(ErrorCode.ABSENCE, ARGUMENT)
        found = tx.execute(
            "SELECT showcase, words FROM argument WHERE idea = %s AND showcase = %s AND side = %s FOR UPDATE",
            (idea, shown.value, side),
        ).fetchone()
        if found is None:
            return Refusal(ErrorCode.ABSENCE, ARGUMENT)
        owner, words = found
    if not isinstance(owner, str) or not isinstance(words, str):
        raise Broken("vn ideas remove: рядок не того виду")
    erased = erase(tx, words)
    if isinstance(erased, Refusal):
        return Refusal(erased.code, field)
    append(
        tx,
        EventType.TEXT_REMOVED,
        showcase=Id("a", owner),
        refs=(erased,),
        codes=(Code(f"{REMOVAL}.{reason}"),),
        nums={"idea": Num(idea, 1, NUMBER_HI)},
    )
    return Removed(idea, shown, side, reason, erased)
