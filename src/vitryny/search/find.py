"""Tool `search`: видача карток як у Google (картка 42; Docs/architecture.md, «Як працює пошук», «Вітрини й пошук»,
«Що дозволено у відповіді»; Docs/flow.md, «Пошук: від тексту до переказу»).

Вхід — рівно одне з трьох:
- `card` — своя картка c- (чужа — `ownership`, немає — `absence`, не `active` чи строк минув — `state`), за бажанням
  `country`; `kind` чи `langs` разом із `card` — `type` цього поля: вид і мови беруться з картки;
- `query` — слова, якими agent описав, кого шукає його людина (без посилань і розмітки — `base/plain.py: fault`,
  інакше `format`; порожні — `length`), з обов'язковим `kind` (немає — `type`), за бажанням `langs` і `country`.
  Слова — запит самого agent, не чужий текст: сервер їх не зберігає й ніде не повертає (ні у відповіді, ні в
  помилці, ні в журналі, ні в курсорі);
- `cursor` — `next` попередньої сторінки, лише сам (з іншим полем — `type` того поля); чужий чи невідомий — `absence`.
Нічого з трьох — `type`, `card`; два — `type` другого.

Відбір (`plan` → `find` → `page`):
1. Колекція пари: Вмію шукає в Шукаю, Шукаю — у Вмію, Інтереси, Романтичні знайомства й Власні
   вітрини (`custom`, картка 46: тему розрізняє вектор з тексту) — між собою (`cards/index.py: PAIRS`).
2. Пошук гібридний, один виклик `retrieval.collections.query` серед об'єктів станів `active` і `standing`
   (`cards/index.py: LIVE`): вектор і слова. Для `card` вектор — той, що порахувала публікація
   (`retrieval.collections.vector`), слова — текст самої картки (`human/member.py: member_text`); для `query` —
   вектор запиту (`retrieval/embed.py`) і самі слова. Ваги RRF рівні (`EQUAL_WORDS`): своєї ваги слів система не
   має (картка 73). Лишаються картки зі схожістю за змістом не нижче `SEARCH_FLOOR` (поріг власника): на ньому
   видача закінчується.
3. База (колекція живе поза транзакцією бази): картка є, того виду, `active`, `expires_at` пізніше за зараз, вітрина
   автора `active` і не своя; хоч одна спільна мова з карткою чи з `langs` (`query` без `langs` мовою не відбирає);
   `country` — лише коли його названо; вітрині з `probe = false` картки перевірочних вітрин (`showcase.probe`,
   уточнення 5) не віддаються, перевірочна бачить усі. Номерів, яких у базі немає, немає й у видачі.
4. Порядок — злиття Google. Сторінка — `SEARCH_PAGE` карток (число власника); решта — рядок `search_page` (sha256
   курсора, вітрина, номери й схожість), а у відповіді `next` — `Secret`; решти немає — `next` null. Курсор строку
   не має (картка 73) і діє лише для тієї самої вітрини; наступна сторінка звіряє кожну картку з базою наново.

Результат: `card`, `kind`, `title` (`out.Title`: назва виду, назва країни, коли є, і коди мов — без чужого тексту),
`member_text` (підсумок — перші слова тексту автора до `SUMMARY_CHARS` знаків з «…»; складає лише
`human/member.py: member_text`; текст стерто — `Unreadable` — картку пропущено), `langs`, `country` (коли є) і
`similarity` (0–100) і `reputation` — довіра автора картки (картка 55): ціле з таблиці `trust` (`rep/trust.py`; рядка
ще немає — 0), спільне для всіх карток вітрини; порядку видачі не змінює. `is_new`, випадкової картки й денного
ліміту немає (картка 73). Відповідь — `{"cards", "next", "standing_query"}`.

Постійний запит (картка 43, `search/standing.py`): перша сторінка пошуку своєю карткою, у якій після відбору бази
нікого немає, робить картку постійною (`mark`, подія `card.standing` — перед `search.made`). `standing_query` — чи
своя картка постійна після цього пошуку: `true` і при кожному наступному пошуку нею, доки вона `active`; для `query`
і наступних сторінок — `false`.

Подія `search.made` — лише для першої сторінки: showcase; refs — k- і c- (коли пошук своєю карткою); codes — вид,
у якому шукали (вид картки чи `kind`); nums — `results` (скільки карток у видачі). Слів запиту в ній немає.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

from vitryny import vocab
from vitryny.base import ids, plain
from vitryny.cards.index import LIVE, PAIRS
from vitryny.cards.publish import ACTIVE, COUNTRIES, KINDS, LANGS
from vitryny.human import member
from vitryny.human.storage import StorageFailed
from vitryny.log.append import append
from vitryny.log.types import EventType
from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.values import Code, Flag, Id, Label, Num, Secret, Title
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.embed import embed
from vitryny.search import standing as standing_query
from vitryny.settings.start import SEARCH_FLOOR, SEARCH_PAGE, SUMMARY_CHARS

Connection = psycopg.Connection[tuple[object, ...]]

CARD, QUERY, KIND, LANGS_FIELD, COUNTRY, CURSOR = "card", "query", "kind", "langs", "country", "cursor"
EQUAL_WORDS = retrieval.WEIGHT_HI // 2  # рівні ваги змісту й слів у RRF — без своєї ваги
SIMILARITY_HI = 100
RESULTS_HI = 2**31 - 1
TRUST_HI = 2**31 - 1  # `trust.value` — integer бази (`rep/trust.py: TRUST_HI`; search не імпортує rep)


class Broken(Exception):
    """Рядок `card` чи `search_page` не того виду: у базу писали повз `cards` і `search`. Текст без значень."""


@dataclass(frozen=True)
class Plan:
    """Перша сторінка: що й де шукати. `words` — слова для пошуку за словами (текст своєї картки чи запит);
    `query` — чи це запит agent (тоді вектор — з `words`)."""

    searched: Code
    card: Id | None
    langs: tuple[str, ...] | None
    country: str | None
    words: str | None
    query: bool
    standing: bool = False  # своя картка вже постійний запит (картка 43)


@dataclass(frozen=True)
class Next:
    """Наступна сторінка: решта видачі з курсора — (номер, схожість) у порядку видачі."""

    rest: tuple[tuple[str, int], ...]


def _one(arguments: Mapping[str, object]) -> str | Refusal:
    given = [name for name in (CARD, QUERY, CURSOR) if name in arguments]
    if not given:
        return Refusal(ErrorCode.TYPE, CARD)
    if len(given) > 1:
        return Refusal(ErrorCode.TYPE, given[1])
    return given[0]


def plan(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Plan | Next | Refusal:
    """Перша транзакція `search`: що шукати чи решта з курсора; відмова — з полем (див. опис модуля)."""
    mode = _one(arguments)
    if isinstance(mode, Refusal):
        return mode
    if mode == CURSOR:
        return _cursor(tx, showcase, arguments)
    try:
        given = arguments.get(COUNTRY)
        country = None if given is None else vocab.code(tx, given, COUNTRY, COUNTRIES).value
        if mode == CARD:
            for extra in (KIND, LANGS_FIELD):
                if extra in arguments:
                    return Refusal(ErrorCode.TYPE, extra)
            return _own(tx, showcase, arguments.get(CARD), country)
        if KIND not in arguments:
            return Refusal(ErrorCode.TYPE, KIND)
        kind = vocab.code(tx, arguments.get(KIND), KIND, KINDS)
        if kind.value not in PAIRS:
            return Refusal(ErrorCode.CODE, KIND)
        raw = arguments.get(LANGS_FIELD)
        langs = None
        if raw is not None:
            if not isinstance(raw, list) or not raw:
                return Refusal(ErrorCode.TYPE if not isinstance(raw, list) else ErrorCode.RANGE, LANGS_FIELD)
            langs = tuple(vocab.code(tx, item, LANGS_FIELD, LANGS).value for item in raw)
    except vocab.Refused as refused:
        return refused.refusal
    words = arguments.get(QUERY)
    if not isinstance(words, str):
        return Refusal(ErrorCode.TYPE, QUERY)
    if not words.strip():
        return Refusal(ErrorCode.LENGTH, QUERY)
    if plain.fault(words) is not None:
        return Refusal(ErrorCode.FORMAT, QUERY)
    return Plan(kind, None, langs, country, words, query=True)


def _own(tx: Connection, showcase: Id, given: object, country: str | None) -> Plan | Refusal:
    """Своя картка: є, своя, `active` і строк не минув; текст — для пошуку за словами (стертий — лише вектор)."""
    try:
        card = Id("c", ids.parse("c", given))
    except ValueError:
        return Refusal(ErrorCode.ABSENCE, CARD)
    row = tx.execute(
        "SELECT showcase, kind, langs, words, state, expires_at > now(), standing FROM card WHERE id = %s",
        (card.value,),
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CARD)
    owner, kind, langs, words, state, alive, standing = row
    if owner != showcase.value:
        return Refusal(ErrorCode.OWNERSHIP, CARD)
    if state != ACTIVE or alive is not True:
        return Refusal(ErrorCode.STATE, CARD)
    if not isinstance(kind, str) or kind not in PAIRS or not isinstance(langs, list) or not isinstance(words, str):
        raise Broken("search: рядок card не того виду")
    try:
        text: str | None = member.member_text(tx, Id("h", words)).text
    except member.Unreadable:
        text = None
    except StorageFailed:
        return Refusal(ErrorCode.FAULT)
    return Plan(
        Code(kind), card, tuple(str(item) for item in langs), country, text, query=False, standing=standing is True
    )


def _cursor(tx: Connection, showcase: Id, arguments: Mapping[str, object]) -> Next | Refusal:
    for extra in (KIND, LANGS_FIELD, COUNTRY):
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
        "SELECT cards, similarity FROM search_page WHERE hash = %s AND showcase = %s",
        (ids.digest(secret.value), showcase.value),
    ).fetchone()
    if row is None:
        return Refusal(ErrorCode.ABSENCE, CURSOR)
    cards, similarity = row
    if not isinstance(cards, list) or not isinstance(similarity, list) or len(cards) != len(similarity):
        raise Broken("search: рядок search_page не того виду")
    return Next(tuple((str(card), int(str(value))) for card, value in zip(cards, similarity, strict=True)))


def find(plan: Plan) -> list[tuple[str, int]]:
    """Між транзакціями (виклики Google не йдуть під замком журналу): (номер, схожість) у порядку видачі, не нижче
    `SEARCH_FLOOR`. Збій Google — `RetrievalFailed`; вектора своєї картки немає — порожньо."""
    pair = PAIRS[plan.searched.value]
    if plan.query:
        [values] = embed([plan.words or ""])
    elif plan.card is not None:
        stored = retrieval.vector(plan.searched.value, plan.card.value)
        if stored is None:
            return []
        values = stored
    else:
        return []
    found = retrieval.query(pair, {"state": LIVE}, values, SEARCH_FLOOR, plan.words, EQUAL_WORDS)
    own = None if plan.card is None else plan.card.value
    return [(number, similarity) for number, similarity in found if number != own and similarity is not None]


def _kept(tx: Connection, showcase: Id, numbers: Sequence[str], plan: Plan | None) -> dict[str, tuple[object, ...]]:
    """Рядки карток, що пройшли відбір бази (пункт 3 опису); `plan` — None для наступної сторінки (вид, мови й країну
    вже відібрала перша)."""
    if not numbers:
        return {}
    sql = (
        "SELECT c.id, c.kind, c.words, c.langs, c.country, coalesce(t.value, 0) FROM card c"
        " JOIN showcase s ON s.id = c.showcase LEFT JOIN trust t ON t.showcase = c.showcase WHERE c.id = ANY(%s) AND c.state = %s AND c.expires_at > now() AND s.state = %s AND c.showcase <> %s"
        " AND (NOT s.probe OR (SELECT probe FROM showcase WHERE id = %s))"
    )
    params: list[object] = [list(numbers), ACTIVE, ACTIVE, showcase.value, showcase.value]
    if plan is not None:
        sql += " AND c.kind = %s"
        params.append(PAIRS[plan.searched.value])
        if plan.langs is not None:
            sql += " AND c.langs && %s"
            params.append(list(plan.langs))
        if plan.country is not None:
            sql += " AND c.country = %s"
            params.append(plan.country)
    return {str(row[0]): row[1:] for row in tx.execute(sql, params).fetchall()}


def _labels(tx: Connection, codes: set[str]) -> dict[str, Label]:
    rows = tx.execute("SELECT code, label FROM code WHERE code = ANY(%s)", (sorted(codes),)).fetchall()
    return {str(code): Label(str(name)) for code, name in rows}


def page(
    tx: Connection, showcase: Id, client: Id, plan: Plan | None, found: Sequence[tuple[str, int]]
) -> Value | Refusal:
    """Друга транзакція `search`: відбір бази, сторінка `SEARCH_PAGE` карток, курсор решти і (для першої сторінки,
    `plan` не None) подія `search.made` — останньою, щоб замок журналу брався після читання Cloud Storage."""
    rows = _kept(tx, showcase, [number for number, _ in found], plan)
    listed = [(number, similarity) for number, similarity in found if number in rows]
    codes = {str(row[0]) for row in rows.values()} | {str(row[3]) for row in rows.values() if row[3] is not None}
    labels = _labels(tx, codes)
    cards: list[Value] = []
    taken = 0
    for number, similarity in listed:
        if len(cards) == SEARCH_PAGE:
            break
        taken += 1
        kind, words, langs, country, reputation = rows[number]
        if (
            not isinstance(kind, str)
            or not isinstance(words, str)
            or not isinstance(langs, list)
            or not isinstance(reputation, int)
        ):
            raise Broken("search: рядок card не того виду")
        try:
            text = member.member_text(tx, Id("h", words), SUMMARY_CHARS)
        except member.Unreadable:
            continue
        except StorageFailed:
            return Refusal(ErrorCode.FAULT)
        lang_codes = tuple(Code(str(item)) for item in langs)
        where = None if country is None else Code(str(country))
        result: dict[str, Value] = {
            "card": Id("c", number),
            "kind": Code(kind),
            "title": Title(labels[kind], None if where is None else labels[where.value], lang_codes),
            "member_text": text,
            "langs": lang_codes,
        }
        if where is not None:
            result["country"] = where
        result["similarity"] = Num(similarity, 0, SIMILARITY_HI)
        result["reputation"] = Num(reputation, 0, TRUST_HI)
        cards.append(result)
    rest = listed[taken:]
    following: Secret | None = None
    if rest:
        following = Secret(ids.secret())
        tx.execute(
            "INSERT INTO search_page (hash, showcase, cards, similarity, created_at) VALUES (%s, %s, %s, %s, %s)",
            (
                ids.digest(following.value),
                showcase.value,
                [number for number, _ in rest],
                [similarity for _, similarity in rest],
                datetime.now(UTC),
            ),
        )
    standing = False
    if plan is not None and plan.card is not None:
        # Постійний запит (картка 43): Google — до `search.made`, щоб замок журналу не тримався на ньому.
        standing = standing_query.mark(tx, showcase, plan.card) if not cards and not rest else plan.standing
    if plan is not None:
        append(
            tx,
            EventType.SEARCH_MADE,
            showcase=showcase,
            refs=(client, *(() if plan.card is None else (plan.card,))),
            codes=(plan.searched,),
            nums={"results": Num(len(listed), 0, RESULTS_HI)},
        )
    return {"cards": tuple(cards), "next": following, "standing_query": Flag(standing)}
