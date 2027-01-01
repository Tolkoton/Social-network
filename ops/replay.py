"""Відтворення стану з журналу `event` і звірка з живими таблицями (`vn log replay`, Docs/conventions.md, «Журнал»).

`State` будується в пам'яті проходом від першого рядка: на кожен тип із `log/types.py` — обробник у `HANDLERS`
(порожній — для подій без стану). `TABLES` порівнюють `State` з таблицями тієї самої транзакції й дають `Diff`.
Token, passkey і ключі не відтворюються: з token береться лише, чи має пара (вітрина, програма) живий доступ.
Нова таблиця стану — новий обробник і нове порівняння тут.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import psycopg

from vitryny.log.types import EventType
from vitryny.rep.trust import TRUST_PROVIDERS
from vitryny.rep.trust import compute as trust_compute

Connection = psycopg.Connection[tuple[object, ...]]

# Час рядка таблиці й `at` події дія бере окремо: розходяться на мікросекунди, не на секунду.
TIME_TOLERANCE = timedelta(seconds=1)
_CREATED_STATE = "active"  # стан нової вітрини й програми: інших подій зміни стану ще немає
_KINDS = frozenset({"dcr", "cimd", "key"})
_BACKDATE_SHOWCASE = "backdate.showcase"  # код ops.backdated, що зсуває created_at вітрини (картка 25)
_BACKDATE_CARD = "backdate.card"  # код ops.backdated, що зсуває created_at і expires_at картки (картка 47)
_CONNECTING = ("access", "refresh", "key")  # kind token, з яким пара підключена; code і сесії сторінок — ні
_HUMAN_KINDS = frozenset({"text", "image"})  # вид слів людини в codes text.screened
_IMAGE = "image"  # вид рядка human_text малюнка (upload.used, картка 44)
_SCREENED_STATES = frozenset({"accepted", "rejected"})  # стан після Model Armor у codes text.screened
# Призначення в codes text.screened (картка 01b, `human/put.py: PURPOSES` і `words`); за ним — мова (не для words).
_PURPOSES = frozenset({"card", "idea", "argument", "reason", "request"})
_WORDS = "words"
_ERASED = "erased"
# codes setting.changed (картка 23; історичні — важелів немає з картки 73): важіль v.…, хто by.…, для вибору — x.…
_LEVER, _BY, _CHOICE = "v.", "by.", "x."
_TOPIC = "w."  # codes subscription.changed (картка 26): теми
_IDEA_OPEN = "open"  # стан нової ідеї (картка 28); далі його міняють idea.accepted і idea.declined (картка 35) і
# idea.withdrawn (картка 76)
_SIDES = frozenset({"for", "against"})  # codes idea.argued і vote.cast (картка 29): сторона
_VOTE_BY = frozenset({"human", "agent"})  # codes vote.cast: хто вирішив
_DECIDED = frozenset({"accepted", "declined"})  # стани ідеї після рішення оператора (картка 35)
_IDEA_WITHDRAWN = "withdrawn"  # знята ідея (картка 76, idea.withdrawn)
_CARD_ACTIVE, _CARD_WITHDRAWN = "active", "withdrawn"  # стани картки (картка 39)
_CARD_EXPIRED = "expired"  # строк минув, зняла нічна робота (картка 47)
_CARD_REMOVED = "removed"  # зняв оператор (картка 69)
_REMOVAL = "removal."  # префікс кодів причини card.removed і text.removed (картка 69)
_REASONS = frozenset({"illegal", "terms", "age"})
_REQUEST_PENDING = "pending"  # стан нового запиту (картка 51); далі його міняє `reply` (картка 52)
_REQUEST_ANSWERS = {"yes": "accepted", "no": "declined"}  # відповідь `request.answered` → стан (картка 52)
# стани запиту з підсумком знайомства (картка 54): обидві `yes` — confirmed (з acquaintance.confirmed), інакше closed
_REQUEST_CONFIRMED, _REQUEST_CLOSED = "confirmed", "closed"
# стани запиту з чатом (картка 53; з карткою 54 — і після підсумку): `meet/chat.py: OPEN`
_CHAT_OPEN = frozenset({"accepted", _REQUEST_CONFIRMED, _REQUEST_CLOSED})
_MET = frozenset({"yes", "no"})  # codes request.confirmed (картка 54)
_REASON = "reason"  # призначення тексту підсумку (`meet/confirm.py: PURPOSE`)
_DELETED = "deleted"  # стан вітрини й карток після showcase.deleted (картка 56)
_REQUEST_EXPIRED = "expired"  # запит pending, коли одну зі сторін видалено (картка 56)
_MERGED = "merged"  # стан вітрини після showcase.merged (картка 89)
_PROVIDERS = frozenset({"google", "github", "linkedin", "facebook", "instagram"})  # codes account.linked (74, 84): сервіс
_LINK_KEY = re.compile(r"[0-9a-f]{64}")  # codes account.linked: key — HMAC-SHA256 hex


@dataclass(frozen=True)
class Event:
    seq: int
    at: datetime
    type: str
    showcase: str | None
    refs: tuple[str, ...]
    codes: tuple[str, ...]
    nums: dict[str, object]


@dataclass(frozen=True)
class Diff:
    """Розбіжність: таблиця, номер рядка, поле. Значень не несе — лише де."""

    table: str
    id: str
    field: str

    def text(self) -> str:
        return f"{self.table} {self.id} {self.field}"


@dataclass
class Showcase:
    state: str
    created_at: datetime
    probe: bool = False  # перевірочна вітрина (ops.probe, картка 42)
    merged_into: str | None = None  # куди злито (showcase.merged, картка 89)


@dataclass
class Client:
    kind: str
    state: str


@dataclass
class HumanText:
    showcase: str | None
    kind: str
    state: str
    at: datetime
    lang: str | None = None
    card: str | None = None  # картка малюнка (upload.used, картка 44); у текстів — немає
    purpose: str | None = None  # призначення з codes text.screened (`words` — слова чату, картка 53)


@dataclass
class Setting:
    value: int | str
    by: str
    idea: int | None
    at: datetime


@dataclass
class Idea:
    showcase: str
    topic: str
    lever: str | None
    value: int | str | None
    words: str
    lang: str
    version_of: int | None
    combines: list[int] | None
    state: str
    created_at: datetime


@dataclass
class Argument:
    words: str
    lang: str
    at: datetime


@dataclass
class Vote:
    side: str
    by: str
    at: datetime


@dataclass
class Card:
    showcase: str
    kind: str
    words: str
    lang: str
    langs: list[str]
    country: str | None
    term: int
    created_at: datetime
    expires_at: datetime
    state: str
    standing: bool = False  # постійний запит (card.standing, картка 43); знімається разом зі станом картки
    removed_for: str | None = None  # причина зняття оператором (card.removed, картка 69)


@dataclass
class Request:
    from_card: str
    to_card: str
    from_showcase: str
    to_showcase: str
    words: str
    state: str
    created_at: datetime
    answered_at: datetime | None = None  # `request.answered` (картка 52)
    answer_words: str | None = None  # h- причини відповіді, коли вона є


@dataclass(frozen=True)
class Confirmation:
    met: bool
    words: str | None  # h- підсумку, коли він є
    liked: bool
    at: datetime


@dataclass(frozen=True)
class ChatMessage:
    request: str
    showcase: str
    at: datetime


@dataclass(frozen=True)
class AccountLink:
    key: str
    at: datetime


@dataclass(frozen=True)
class Trust:
    value: int
    at: datetime  # at події trust.computed, що дала цей бал (картка 55)


@dataclass
class State:
    events: int = 0
    showcases: dict[str, Showcase] = field(default_factory=dict)
    clients: dict[str, Client] = field(default_factory=dict)
    pairs: dict[tuple[str, str], bool] = field(default_factory=dict)  # (a-, k-) → підключена
    codes: dict[str, int] = field(default_factory=dict)  # код словника → version (назви — з vocab/data у git)
    texts: dict[str, HumanText] = field(default_factory=dict)  # h- → вітрина, вид, стан, час (самих слів немає)
    settings: dict[tuple[str, int], Setting] = field(default_factory=dict)  # (важіль, версія) → значення, хто, ідея
    subscriptions: dict[tuple[str, str], datetime] = field(default_factory=dict)  # (a-, w.…) → коли підписалася
    ideas: dict[int, Idea] = field(default_factory=dict)  # номер ідеї → вітрина, тема, важіль, h-, мова, зв'язки, стан
    arguments: dict[tuple[int, str, str], Argument] = field(default_factory=dict)  # (ідея, a-, сторона) → h-, мова
    votes: dict[tuple[int, str], Vote] = field(default_factory=dict)  # (ідея, a-) → сторона, хто, час
    cards: dict[str, Card] = field(default_factory=dict)  # c- → вітрина, вид, h-, мова тексту, мови, країна, строк, стан
    requests: dict[str, Request] = field(default_factory=dict)  # r- → картки, вітрини, h-, стан, час
    messages: dict[str, ChatMessage] = field(default_factory=dict)  # h- слів чату → запит, автор, час (картка 53)
    # (r-, a- сторони) → чи відбулося, h- підсумку, лайк, час (картка 54)
    confirmations: dict[tuple[str, str], Confirmation] = field(default_factory=dict)
    likes: set[tuple[str, str]] = field(default_factory=set)  # (r-, a- того, хто вподобав) з acquaintance.liked
    # (a-, сервіс) → key і час (картка 74): підключені акаунти
    links: dict[tuple[str, str], AccountLink] = field(default_factory=dict)
    trust: dict[str, Trust] = field(default_factory=dict)  # a- → бал і час (картка 55): рядки trust
    diffs: list[Diff] = field(default_factory=list)  # події, з яких стану не відтворити


def _nothing(state: State, event: Event) -> None:
    """Подія без стану."""


def _bad(state: State, event: Event, what: str) -> None:
    state.diffs.append(Diff("подія", f"{event.type} seq {event.seq}", what))


def _ref(event: Event, kind: str) -> str | None:
    """Перший номер виду `kind` у refs."""
    return next((ref for ref in event.refs if ref.startswith(f"{kind}-")), None)


def _showcase_created(state: State, event: Event) -> None:
    if event.showcase is None:
        _bad(state, event, "без showcase")
        return
    if event.showcase in state.showcases:
        _bad(state, event, "вітрина вдруге")
        return
    state.showcases[event.showcase] = Showcase(_CREATED_STATE, event.at)


def _client_registered(state: State, event: Event) -> None:
    number = _ref(event, "k")
    kind = next((code for code in event.codes if code in _KINDS), None)
    if number is None or kind is None:
        _bad(state, event, "без k- чи виду програми")
        return
    if number in state.clients:
        _bad(state, event, "програма вдруге")
        return
    state.clients[number] = Client(kind, _CREATED_STATE)


def _connected(state: State, event: Event) -> None:
    showcase, client = _ref(event, "a"), _ref(event, "k")
    if showcase is None or client is None:
        _bad(state, event, "без пари a-, k-")
        return
    state.pairs[(showcase, client)] = True


def _disconnected(state: State, event: Event) -> None:
    """`client.disconnected` (картка 19): пара a-, k- більше не підключена."""
    showcase, client = _ref(event, "a"), _ref(event, "k")
    if showcase is None or client is None:
        _bad(state, event, "без пари a-, k-")
        return
    state.pairs[(showcase, client)] = False


def _backdated(state: State, event: Event) -> None:
    """З кодом `backdate.showcase` — зсув created_at вітрини на nums.days назад; з `backdate.card` (картка 47) —
    created_at і expires_at картки c- з refs; без коду (token) — без стану."""
    if _BACKDATE_CARD in event.codes:
        _backdated_card(state, event)
        return
    if _BACKDATE_SHOWCASE not in event.codes:
        return
    showcase, days = _ref(event, "a"), event.nums.get("days")
    if showcase is None or not isinstance(days, int) or isinstance(days, bool):
        _bad(state, event, "без a- чи days")
        return
    found = state.showcases.get(showcase)
    if found is None:
        _bad(state, event, "вітрини ще немає")
        return
    found.created_at -= timedelta(days=days)


def _backdated_card(state: State, event: Event) -> None:
    number, days = _ref(event, "c"), event.nums.get("days")
    if number is None or not isinstance(days, int) or isinstance(days, bool):
        _bad(state, event, "без c- чи days")
        return
    found = state.cards.get(number)
    if found is None:
        _bad(state, event, "картки ще немає")
        return
    if found.showcase != event.showcase:
        _bad(state, event, "картка іншої вітрини")
        return
    found.created_at -= timedelta(days=days)
    found.expires_at -= timedelta(days=days)


def _probe(state: State, event: Event) -> None:
    """Вітрина стала перевірочною (`ops/probe.py`, картка 42)."""
    showcase = _ref(event, "a")
    if showcase is None or showcase != event.showcase:
        _bad(state, event, "без a-")
        return
    found = state.showcases.get(showcase)
    if found is None:
        _bad(state, event, "вітрини ще немає")
        return
    if found.probe:
        _bad(state, event, "probe вдруге")
        return
    found.probe = True


def _vocab_loaded(state: State, event: Event) -> None:
    """Нові й змінені коди словника дістають version події; назви не відтворюються — їхнє джерело vocab/data."""
    version = event.nums.get("version")
    if not event.codes or not isinstance(version, int) or isinstance(version, bool):
        _bad(state, event, "без codes чи version")
        return
    for code in event.codes:
        state.codes[code] = version


def _text_screened(state: State, event: Event) -> None:
    """Новий рядок human_text: h- з refs, вид, мова і стан з codes (коди фільтрів не порівнюються — їх несе verdict).

    Мова — код одразу після призначення (`card`, `idea`, …; для `words` її немає); події до картки 01b — без
    призначення й мови (NULL).
    """
    number = _ref(event, "h")
    kind = next((code for code in event.codes if code in _HUMAN_KINDS), None)
    screened = next((code for code in event.codes if code in _SCREENED_STATES), None)
    if number is None or kind is None or screened is None:
        _bad(state, event, "без h-, виду чи стану")
        return
    if number in state.texts:
        _bad(state, event, "текст вдруге")
        return
    lang = None
    at = next((i for i, code in enumerate(event.codes) if code in _PURPOSES or code == _WORDS), None)
    if at is not None and event.codes[at] != _WORDS:
        after = event.codes[at + 1] if at + 1 < len(event.codes) else None
        if after is None or after in _SCREENED_STATES:
            _bad(state, event, "призначення без мови")
            return
        lang = after
    purpose = None if at is None else event.codes[at]
    state.texts[number] = HumanText(event.showcase, kind, screened, event.at, lang, purpose=purpose)


def _text_erased(state: State, event: Event) -> None:
    number = _ref(event, "h")
    found = state.texts.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "тексту ще немає")
        return
    found.state = _ERASED


def _upload_used(state: State, event: Event) -> None:
    """Малюнок дійшов до Model Armor (картка 44): є h- — новий рядок human_text kind image з карткою c- і станом з
    codes (accepted, rejected); без h- (size, format, fault, token) — стану немає."""
    number = _ref(event, "h")
    if number is None:
        return
    card = _ref(event, "c")
    screened = next((code for code in event.codes if code in _SCREENED_STATES), None)
    if card is None or screened is None:
        _bad(state, event, "малюнок без c- чи стану")
        return
    if number in state.texts:
        _bad(state, event, "малюнок вдруге")
        return
    state.texts[number] = HumanText(event.showcase, _IMAGE, screened, event.at, None, card)


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _setting_changed(state: State, event: Event) -> None:
    """Нова версія налаштування: важіль, хто й вибір — з codes, version, value (число) й idea — з nums."""
    lever = next((code for code in event.codes if code.startswith(_LEVER)), None)
    by = next((code.removeprefix(_BY) for code in event.codes if code.startswith(_BY)), None)
    chosen = next((code for code in event.codes if code.startswith(_CHOICE)), None)
    version, number = _int(event.nums.get("version")), _int(event.nums.get("value"))
    value = number if number is not None else chosen
    if lever is None or by is None or version is None or value is None:
        _bad(state, event, "без важеля, хто, версії чи значення")
        return
    if (lever, version) in state.settings:
        _bad(state, event, "версія вдруге")
        return
    state.settings[(lever, version)] = Setting(value, by, _int(event.nums.get("idea")), event.at)


def _subscription_changed(state: State, event: Event) -> None:
    """Новий набір тем вітрини (картка 26): теми не з набору зникають, нові дістають `at` події, решта — свій."""
    if event.showcase is None or _ref(event, "k") is None:
        _bad(state, event, "без showcase чи k-")
        return
    if any(not code.startswith(_TOPIC) for code in event.codes):
        _bad(state, event, "код не тема")
        return
    chosen = set(event.codes)
    for key in [key for key in state.subscriptions if key[0] == event.showcase and key[1] not in chosen]:
        del state.subscriptions[key]
    for code in chosen:
        state.subscriptions.setdefault((event.showcase, code), event.at)


def _idea_added(state: State, event: Event) -> None:
    """Нова ідея (картка 28): тема, важіль і вибір (лише в ідеях до картки 73) — за префіксом codes, мова — код без
    префікса; h- з refs; номер, число й зв'язки — з nums. Стан — `open`."""
    topic = next((code for code in event.codes if code.startswith(_TOPIC)), None)
    lever = next((code for code in event.codes if code.startswith(_LEVER)), None)
    chosen = next((code for code in event.codes if code.startswith(_CHOICE)), None)
    lang = next((code for code in event.codes if not code.startswith((_TOPIC, _LEVER, _CHOICE))), None)
    number, words = _int(event.nums.get("idea")), _ref(event, "h")
    if event.showcase is None or _ref(event, "k") is None or topic is None or lang is None:
        _bad(state, event, "без showcase, k-, теми чи мови")
        return
    if number is None or words is None:
        _bad(state, event, "без номера чи h-")
        return
    if number in state.ideas:
        _bad(state, event, "ідея вдруге")
        return
    count = _int(event.nums.get("value"))
    value: int | str | None = count if count is not None else chosen
    if (lever is None) != (value is None):
        _bad(state, event, "важіль без значення")
        return
    first, second = _int(event.nums.get("combines_1")), _int(event.nums.get("combines_2"))
    combines = [first, second] if first is not None and second is not None else None
    state.ideas[number] = Idea(
        event.showcase,
        topic,
        lever,
        value,
        words,
        lang,
        _int(event.nums.get("version_of")),
        combines,
        _IDEA_OPEN,
        event.at,
    )


def _idea_argued(state: State, event: Event) -> None:
    """Новий аргумент (картка 29): сторона — з codes, мова — інший код; h- з refs; ідея — з nums."""
    side = next((code for code in event.codes if code in _SIDES), None)
    lang = next((code for code in event.codes if code not in _SIDES), None)
    number, words = _int(event.nums.get("idea")), _ref(event, "h")
    if event.showcase is None or _ref(event, "k") is None or side is None or lang is None:
        _bad(state, event, "без showcase, k-, сторони чи мови")
        return
    if number is None or words is None:
        _bad(state, event, "без ідеї чи h-")
        return
    if number not in state.ideas:
        _bad(state, event, "ідеї ще немає")
        return
    key = (number, event.showcase, side)
    if key in state.arguments:
        _bad(state, event, "аргумент вдруге")
        return
    state.arguments[key] = Argument(words, lang, event.at)


def _vote_cast(state: State, event: Event) -> None:
    """Новий голос (картка 29): сторона й хто — з codes; ідея — з nums."""
    side = next((code for code in event.codes if code in _SIDES), None)
    by = next((code for code in event.codes if code in _VOTE_BY), None)
    number = _int(event.nums.get("idea"))
    if event.showcase is None or _ref(event, "k") is None or side is None or by is None or number is None:
        _bad(state, event, "без showcase, k-, сторони, хто чи ідеї")
        return
    if number not in state.ideas:
        _bad(state, event, "ідеї ще немає")
        return
    key = (number, event.showcase)
    if key in state.votes:
        _bad(state, event, "голос вдруге")
        return
    state.votes[key] = Vote(side, by, event.at)


def _decided(state: State, event: Event, to: str) -> None:
    """Рішення оператора (картка 35): ідея з nums, тема з codes — та сама, що в ідеї; стан — `to`. Рішення про вже
    вирішену ідею — розбіжність (`workshop/decide.py` його відмовляє)."""
    number = _int(event.nums.get("idea"))
    found = state.ideas.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "ідеї ще немає")
        return
    if event.codes != (found.topic,):
        _bad(state, event, "тема не та")
        return
    if found.state in _DECIDED or found.state == _IDEA_WITHDRAWN:
        _bad(state, event, "рішення вдруге чи про зняту ідею")
        return
    found.state = to


def _idea_accepted(state: State, event: Event) -> None:
    _decided(state, event, "accepted")


def _idea_declined(state: State, event: Event) -> None:
    _decided(state, event, "declined")


def _idea_withdrawn(state: State, event: Event) -> None:
    """Зняття ідеї (картка 76, `workshop/withdraw.py`): ідея з nums, тема з codes і вітрина — ті самі, що в ідеї; лише
    з `open`. Стан — `withdrawn`."""
    number = _int(event.nums.get("idea"))
    found = state.ideas.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "ідеї ще немає")
        return
    if event.codes != (found.topic,) or event.showcase != found.showcase:
        _bad(state, event, "тема чи вітрина не та")
        return
    if found.state != _IDEA_OPEN:
        _bad(state, event, "знято не з open")
        return
    found.state = _IDEA_WITHDRAWN


def _card_published(state: State, event: Event) -> None:
    """Нова картка (картка 39): c-, k-, h- з refs; codes — вид, мова тексту, мови (стільки, скільки nums.langs),
    країна (коли є); nums.term — строк. Стан — `active`, `expires_at` = `at` + term днів."""
    number, words = _ref(event, "c"), _ref(event, "h")
    term, count = _int(event.nums.get("term")), _int(event.nums.get("langs"))
    if event.showcase is None or number is None or words is None or _ref(event, "k") is None:
        _bad(state, event, "без showcase, c-, k- чи h-")
        return
    if term is None or count is None or count < 1 or len(event.codes) not in (2 + count, 3 + count):
        _bad(state, event, "без строку чи мови й країна не за nums.langs")
        return
    if number in state.cards:
        _bad(state, event, "картка вдруге")
        return
    country = event.codes[2 + count] if len(event.codes) == 3 + count else None
    state.cards[number] = Card(
        event.showcase,
        event.codes[0],
        words,
        event.codes[1],
        list(event.codes[2 : 2 + count]),
        country,
        term,
        event.at,
        event.at + timedelta(days=term),
        _CARD_ACTIVE,
    )


def _card_withdrawn(state: State, event: Event) -> None:
    """Вітрина зняла свою картку (картка 39): c- з refs; картка тієї самої вітрини й `active`, стан — `withdrawn`."""
    number = _ref(event, "c")
    found = state.cards.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "картки ще немає")
        return
    if found.showcase != event.showcase:
        _bad(state, event, "картка іншої вітрини")
        return
    if found.state != _CARD_ACTIVE:
        _bad(state, event, "зняття не active")
        return
    found.state = _CARD_WITHDRAWN
    found.standing = False


def _card_standing(state: State, event: Event) -> None:
    """Картка стала постійним запитом (картка 43): c- з refs; картка тієї самої вітрини, `active` і ще не постійна."""
    number = _ref(event, "c")
    found = state.cards.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "картки ще немає")
        return
    if found.showcase != event.showcase:
        _bad(state, event, "картка іншої вітрини")
        return
    if found.state != _CARD_ACTIVE or found.standing:
        _bad(state, event, "постійний запит не з active чи вдруге")
        return
    found.standing = True


def _card_expired(state: State, event: Event) -> None:
    """Строк картки минув (картка 47): c- з refs; картка тієї самої вітрини, `active`, і `expires_at` не пізніше за
    `at` події; стан — `expired`, постійний запит знято."""
    number = _ref(event, "c")
    found = state.cards.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "картки ще немає")
        return
    if found.showcase != event.showcase:
        _bad(state, event, "картка іншої вітрини")
        return
    if found.state != _CARD_ACTIVE or found.expires_at - TIME_TOLERANCE > event.at:
        _bad(state, event, "зняття не active чи до строку")
        return
    found.state = _CARD_EXPIRED
    found.standing = False


def _reason(event: Event) -> str | None:
    """Причина з коду `removal.<причина>` (картка 69); інших кодів немає."""
    if len(event.codes) != 1 or not event.codes[0].startswith(_REMOVAL):
        return None
    reason = event.codes[0].removeprefix(_REMOVAL)
    return reason if reason in _REASONS else None


def _card_removed(state: State, event: Event) -> None:
    """Оператор зняв картку (картка 69): c- з refs; картка тієї самої вітрини й `active`, причина — з codes; стан —
    `removed`, постійний запит знято. Текст стирає `text.erased` поруч."""
    number = _ref(event, "c")
    found = state.cards.get(number) if number is not None else None
    if found is None:
        _bad(state, event, "картки ще немає")
        return
    if found.showcase != event.showcase:
        _bad(state, event, "картка іншої вітрини")
        return
    reason = _reason(event)
    if found.state != _CARD_ACTIVE or reason is None:
        _bad(state, event, "зняття не active чи без причини")
        return
    found.state = _CARD_REMOVED
    found.removed_for = reason
    found.standing = False


def _text_removed(state: State, event: Event) -> None:
    """Оператор стер текст ідеї чи аргументу (картка 69): стану не несе (його несе `text.erased`), лише звірка — текст
    уже стерто, причина є."""
    number = _ref(event, "h")
    found = state.texts.get(number) if number is not None else None
    if found is None or found.state != _ERASED or _reason(event) is None:
        _bad(state, event, "текст не стерто чи без причини")


def _showcase_deleted(state: State, event: Event) -> None:
    """Людина видалила себе (картка 56): showcase і refs — a-. Вітрина є й `active`, жодного її тексту `accepted` (усі
    стерто `text.erased` поруч). Стан вітрини — `deleted`; її картки, крім знятих оператором, — `deleted` без
    постійного запиту; запити `pending` з нею — `expired`; її підписки й повідомлення чату — стерто; її пари з
    програмами — відключені (усі її token відкликано). nums cards, requests, subscriptions і messages мають збігтися
    з тим, що змінено тут."""
    number = event.showcase
    found = state.showcases.get(number) if number is not None else None
    if number is None or found is None or _ref(event, "a") != number:
        _bad(state, event, "вітрини немає чи refs не вона")
        return
    if found.state != _CREATED_STATE:
        _bad(state, event, "вітрина не active")
        return
    if any(text.showcase == number and text.state == "accepted" for text in state.texts.values()):
        _bad(state, event, "текст вітрини не стерто")
        return
    if any(showcase == number for showcase, _ in state.links):
        _bad(state, event, "акаунти вітрини не відключено")  # account.unlinked іде перед showcase.deleted (картка 74)
        return
    found.state = _DELETED
    cards = 0
    for card in state.cards.values():
        if card.showcase == number and card.state not in (_CARD_REMOVED, _DELETED):
            card.state = _DELETED
            card.standing = False
            cards += 1
    requests = 0
    for request in state.requests.values():
        if request.state == _REQUEST_PENDING and number in (request.from_showcase, request.to_showcase):
            request.state = _REQUEST_EXPIRED
            requests += 1
    subscriptions = [key for key in state.subscriptions if key[0] == number]
    for key in subscriptions:
        del state.subscriptions[key]
    messages = [words for words, message in state.messages.items() if message.showcase == number]
    for words in messages:
        del state.messages[words]
    for pair in state.pairs:
        if pair[0] == number:
            state.pairs[pair] = False
    counted = {"cards": cards, "requests": requests, "subscriptions": len(subscriptions), "messages": len(messages)}
    for name, value in counted.items():
        if event.nums.get(name) != value:
            _bad(state, event, f"nums.{name} не збігся")


def _showcase_merged(state: State, event: Event) -> None:
    """Людина злила двійника B у вітрину A (картка 89, `auth/merge.py`): showcase — A; refs — a- B, a- A. Обидві є,
    різні й `active`, акаунтів того самого сервісу в обох немає. Запити між A і B — стерто з їхнім чатом,
    підтвердженнями й лайками (`removed`); подвійні підписки, аргументи й голоси — лишаються лише A (`dropped`); усе
    інше B — акаунти, тексти, картки, ідеї, запити, чат, підтвердження, лайки й пари з програмами (token не
    відкликано) — тепер A. B — `merged`, куди — A. nums, які журнал може відтворити (без passkeys і tokens), мають
    збігтися з тим, що змінено тут."""
    sides = [ref for ref in event.refs if ref.startswith("a-")]
    if event.showcase is None or len(sides) != 2 or sides[1] != event.showcase or sides[0] == sides[1]:
        _bad(state, event, "showcase не A чи refs не B, A")
        return
    b, a = sides
    source, owner = state.showcases.get(b), state.showcases.get(a)
    if source is None or owner is None or source.state != _CREATED_STATE or owner.state != _CREATED_STATE:
        _bad(state, event, "вітрини немає чи вона не active")
        return
    if {provider for showcase, provider in state.links if showcase == a} & {
        provider for showcase, provider in state.links if showcase == b
    }:
        _bad(state, event, "в обох акаунт того самого сервісу")
        return
    between = {
        number for number, found in state.requests.items() if {found.from_showcase, found.to_showcase} == {a, b}
    }
    for number in between:
        del state.requests[number]
    for words in [words for words, message in state.messages.items() if message.request in between]:
        del state.messages[words]
    for key in [key for key in state.confirmations if key[0] in between]:
        del state.confirmations[key]
    state.likes = {like for like in state.likes if like[0] not in between}
    dropped = 0
    counted: dict[str, int] = {}
    for (showcase, provider) in [key for key in state.links if key[0] == b]:
        state.links[(a, provider)] = state.links.pop((showcase, provider))
        counted["accounts"] = counted.get("accounts", 0) + 1
    for (showcase, client), connected in [item for item in state.pairs.items() if item[0][0] == b]:
        del state.pairs[(showcase, client)]
        state.pairs[(a, client)] = state.pairs.get((a, client), False) or connected
    for text in state.texts.values():
        if text.showcase == b:
            text.showcase = a
            counted["texts"] = counted.get("texts", 0) + 1
    for card in state.cards.values():
        if card.showcase == b:
            card.showcase = a
            counted["cards"] = counted.get("cards", 0) + 1
    for idea in state.ideas.values():
        if idea.showcase == b:
            idea.showcase = a
            counted["ideas"] = counted.get("ideas", 0) + 1
    for (showcase, topic) in [key for key in state.subscriptions if key[0] == b]:
        at = state.subscriptions.pop((showcase, topic))
        if (a, topic) in state.subscriptions:
            dropped += 1
        else:
            state.subscriptions[(a, topic)] = at
            counted["subscriptions"] = counted.get("subscriptions", 0) + 1
    for (idea_number, showcase, side) in [key for key in state.arguments if key[1] == b]:
        argument = state.arguments.pop((idea_number, showcase, side))
        if (idea_number, a, side) in state.arguments:
            dropped += 1
        else:
            state.arguments[(idea_number, a, side)] = argument
            counted["arguments"] = counted.get("arguments", 0) + 1
    for (idea_number, showcase) in [key for key in state.votes if key[1] == b]:
        vote = state.votes.pop((idea_number, showcase))
        if (idea_number, a) in state.votes:
            dropped += 1
        else:
            state.votes[(idea_number, a)] = vote
            counted["votes"] = counted.get("votes", 0) + 1
    for request in state.requests.values():
        if b in (request.from_showcase, request.to_showcase):
            request.from_showcase = a if request.from_showcase == b else request.from_showcase
            request.to_showcase = a if request.to_showcase == b else request.to_showcase
            counted["requests"] = counted.get("requests", 0) + 1
    for words, message in list(state.messages.items()):
        if message.showcase == b:
            state.messages[words] = ChatMessage(message.request, a, message.at)
            counted["messages"] = counted.get("messages", 0) + 1
    for (number, showcase) in [key for key in state.confirmations if key[1] == b]:
        state.confirmations[(number, a)] = state.confirmations.pop((number, showcase))
        counted["confirmations"] = counted.get("confirmations", 0) + 1
    state.likes = {(number, a if liker == b else liker) for number, liker in state.likes}
    source.state = _MERGED
    source.merged_into = a
    counted.update(dropped=dropped, removed=len(between))
    for name in ("accounts", "texts", "cards", "subscriptions", "ideas", "arguments", "votes", "requests", "messages",
                 "confirmations", "dropped", "removed"):
        if event.nums.get(name) != counted.get(name, 0):
            _bad(state, event, f"nums.{name} не збігся")


def _request_sent(state: State, event: Event) -> None:
    """Новий запит на знайомство (картка 51): refs — r-, c- відправника, c- отримувача, a- отримувача, h- тексту;
    codes — мова. Картка відправника — його й `active`, картка отримувача — вітрини a- і `active`; між цими картками
    ще немає `pending`. Стан — `pending`."""
    cards = [ref for ref in event.refs if ref.startswith("c-")]
    number, recipient, words = _ref(event, "r"), _ref(event, "a"), _ref(event, "h")
    if event.showcase is None or number is None or recipient is None or words is None or len(cards) != 2:
        _bad(state, event, "без showcase, r-, двох c-, a- чи h-")
        return
    if len(event.codes) != 1:
        _bad(state, event, "codes не одна мова")
        return
    if number in state.requests:
        _bad(state, event, "запит вдруге")
        return
    mine, other = state.cards.get(cards[0]), state.cards.get(cards[1])
    if mine is None or other is None:
        _bad(state, event, "картки ще немає")
        return
    if mine.showcase != event.showcase or other.showcase != recipient or recipient == event.showcase:
        _bad(state, event, "картки не тих вітрин")
        return
    if mine.state != _CARD_ACTIVE or other.state != _CARD_ACTIVE:
        _bad(state, event, "картка не active")
        return
    text = state.texts.get(words)
    if text is None or text.showcase != event.showcase or text.state != "accepted" or text.lang != event.codes[0]:
        _bad(state, event, "текст не той")
        return
    pair = {cards[0], cards[1]}
    if any(
        found.state == _REQUEST_PENDING and {found.from_card, found.to_card} == pair
        for found in state.requests.values()
    ):
        _bad(state, event, "pending між картками вдруге")
        return
    state.requests[number] = Request(cards[0], cards[1], event.showcase, recipient, words, _REQUEST_PENDING, event.at)


def _request_answered(state: State, event: Event) -> None:
    """Відповідь на запит (картка 52): showcase — отримувач; refs — r-, a- відправника, h- причини (коли є); codes —
    `yes` чи `no`. Запит є, `pending`, його отримувач — showcase, відправник — a-; текст причини — отримувача й
    `accepted`. Стан — `accepted` чи `declined`, час і h- відповіді."""
    number, sender, words = _ref(event, "r"), _ref(event, "a"), _ref(event, "h")
    if event.showcase is None or number is None or sender is None:
        _bad(state, event, "без showcase, r- чи a-")
        return
    if len(event.codes) != 1 or event.codes[0] not in _REQUEST_ANSWERS:
        _bad(state, event, "codes не yes і не no")
        return
    found = state.requests.get(number)
    if found is None:
        _bad(state, event, "запиту немає")
        return
    if found.to_showcase != event.showcase or found.from_showcase != sender:
        _bad(state, event, "запит не тих вітрин")
        return
    if found.state != _REQUEST_PENDING:
        _bad(state, event, "запит не pending")
        return
    if words is not None:
        text = state.texts.get(words)
        if text is None or text.showcase != event.showcase or text.state != "accepted":
            _bad(state, event, "текст не той")
            return
    found.state = _REQUEST_ANSWERS[event.codes[0]]
    found.answered_at = event.at
    found.answer_words = words


def _chat_posted(state: State, event: Event) -> None:
    """Повідомлення чату (картка 53): showcase — автор; refs — r-, h-. Запит є й з чатом (`accepted`, а з карткою 54
    ще `confirmed` і `closed`), автор — одна з двох
    сторін; текст — автора, `accepted`, призначення `words`, у чаті ще не був. Новий рядок chat_message."""
    number, words = _ref(event, "r"), _ref(event, "h")
    if event.showcase is None or number is None or words is None:
        _bad(state, event, "без showcase, r- чи h-")
        return
    found = state.requests.get(number)
    if found is None:
        _bad(state, event, "запиту немає")
        return
    if event.showcase not in (found.from_showcase, found.to_showcase):
        _bad(state, event, "автор не сторона запиту")
        return
    if found.state not in _CHAT_OPEN:
        _bad(state, event, "запит без чату")
        return
    text = state.texts.get(words)
    if text is None or text.showcase != event.showcase or text.state != "accepted" or text.purpose != _WORDS:
        _bad(state, event, "текст не той")
        return
    if words in state.messages:
        _bad(state, event, "повідомлення вдруге")
        return
    state.messages[words] = ChatMessage(number, event.showcase, event.at)


def _request_confirmed(state: State, event: Event) -> None:
    """Підтвердження знайомства (картка 54): showcase — сторона; refs — r-, h- підсумку (коли є); codes — `yes` чи
    `no`; nums — liked 0 чи 1 (1 лише з `yes`). Запит є й `accepted`, showcase — одна з двох сторін і ще не
    підтверджувала; текст — цієї сторони, `accepted`, призначення `reason`. Новий рядок confirmation; коли друга
    сторона вже підтвердила, а `yes` сказали не обидві — стан `closed` (обидві `yes` — стан дасть
    acquaintance.confirmed)."""
    number, words = _ref(event, "r"), _ref(event, "h")
    if event.showcase is None or number is None:
        _bad(state, event, "без showcase чи r-")
        return
    liked = event.nums.get("liked")
    if len(event.codes) != 1 or event.codes[0] not in _MET or liked not in (0, 1) or isinstance(liked, bool):
        _bad(state, event, "codes не yes і не no чи liked не 0 і не 1")
        return
    met = event.codes[0] == "yes"
    if liked and not met:
        _bad(state, event, "лайк без yes")
        return
    found = state.requests.get(number)
    if found is None:
        _bad(state, event, "запиту немає")
        return
    if event.showcase not in (found.from_showcase, found.to_showcase):
        _bad(state, event, "showcase не сторона запиту")
        return
    if (number, event.showcase) in state.confirmations:
        _bad(state, event, "підтвердження вдруге")
        return
    if found.state != _REQUEST_ANSWERS["yes"]:
        _bad(state, event, "запит не accepted")
        return
    if words is not None:
        text = state.texts.get(words)
        if text is None or text.showcase != event.showcase or text.state != "accepted" or text.purpose != _REASON:
            _bad(state, event, "текст не той")
            return
    state.confirmations[(number, event.showcase)] = Confirmation(met, words, bool(liked), event.at)
    other = found.to_showcase if event.showcase == found.from_showcase else found.from_showcase
    second = state.confirmations.get((number, other))
    if second is not None and not (met and second.met):
        found.state = _REQUEST_CLOSED


def _acquaintance_confirmed(state: State, event: Event) -> None:
    """Знайомство підтвердили обидві (картка 54): showcase немає; refs — a- відправника, a- отримувача, r-. Запит є й
    `accepted`, обидві сторони підтвердили з `yes`. Стан — `confirmed`."""
    sides = [ref for ref in event.refs if ref.startswith("a-")]
    number = _ref(event, "r")
    if event.showcase is not None or number is None or len(sides) != 2:
        _bad(state, event, "showcase є чи без r- і двох a-")
        return
    found = state.requests.get(number)
    if found is None:
        _bad(state, event, "запиту немає")
        return
    if sides != [found.from_showcase, found.to_showcase]:
        _bad(state, event, "вітрини не того запиту")
        return
    first, second = state.confirmations.get((number, sides[0])), state.confirmations.get((number, sides[1]))
    if found.state != _REQUEST_ANSWERS["yes"] or first is None or second is None or not (first.met and second.met):
        _bad(state, event, "запит не accepted чи не обидві yes")
        return
    found.state = _REQUEST_CONFIRMED


def _acquaintance_liked(state: State, event: Event) -> None:
    """Лайк у підтвердженому знайомстві (картка 54): showcase немає; refs — a- того, хто вподобав, a- кого, r-. Запит
    `confirmed`, обидві a- — його сторони, підтвердження першої — з лайком, лайк ще не записано."""
    sides = [ref for ref in event.refs if ref.startswith("a-")]
    number = _ref(event, "r")
    if event.showcase is not None or number is None or len(sides) != 2:
        _bad(state, event, "showcase є чи без r- і двох a-")
        return
    found = state.requests.get(number)
    if found is None or found.state != _REQUEST_CONFIRMED:
        _bad(state, event, "запиту немає чи він не confirmed")
        return
    if set(sides) != {found.from_showcase, found.to_showcase} or sides[0] == sides[1]:
        _bad(state, event, "вітрини не того запиту")
        return
    mine = state.confirmations.get((number, sides[0]))
    if mine is None or not mine.liked or (number, sides[0]) in state.likes:
        _bad(state, event, "лайку немає чи він вдруге")
        return
    state.likes.add((number, sides[0]))


def _link_codes(state: State, event: Event) -> tuple[str, str, str] | None:
    """(a-, сервіс, key) з account.linked чи account.unlinked; не такі — розбіжність і None."""
    if event.showcase is None or len(event.codes) != 2:
        _bad(state, event, "без showcase чи codes не сервіс і key")
        return None
    provider, key = event.codes
    if provider not in _PROVIDERS or _LINK_KEY.fullmatch(key) is None:
        _bad(state, event, "codes не сервіс і key")
        return None
    return event.showcase, provider, key


def _account_linked(state: State, event: Event) -> None:
    """Підключено акаунт (картка 74): showcase — вітрина, `active`; codes — сервіс, key. У вітрини ще немає акаунта
    цього сервісу, а цей акаунт (сервіс, key) — ні в кого. Новий рядок account_link."""
    found = _link_codes(state, event)
    if found is None:
        return
    showcase, provider, key = found
    owner = state.showcases.get(showcase)
    if owner is None or owner.state != _CREATED_STATE:
        _bad(state, event, "вітрини немає чи вона не active")
        return
    if (showcase, provider) in state.links:
        _bad(state, event, "сервіс у вітрини вдруге")
        return
    if any(name == provider and link.key == key for (_, name), link in state.links.items()):
        _bad(state, event, "акаунт уже в іншої вітрини")
        return
    state.links[(showcase, provider)] = AccountLink(key, event.at)


def _account_unlinked(state: State, event: Event) -> None:
    """Відключено акаунт (картка 74; і при showcase.deleted): рядок (вітрина, сервіс) з тим самим key є — стерто."""
    found = _link_codes(state, event)
    if found is None:
        return
    showcase, provider, key = found
    link = state.links.get((showcase, provider))
    if link is None or link.key != key:
        _bad(state, event, "такого акаунта у вітрини немає")
        return
    del state.links[(showcase, provider)]


def _trust_computed(state: State, event: Event) -> None:
    """Нічна робота порахувала довіру (картка 55): showcase, refs і codes немає; nums — showcases і nonzero. Звірка з
    `rep/trust.py: compute` на даних журналу до цієї події: вітрини `active`, їхні підключені акаунти, знайомства
    `confirmed` і лайки в них між двома вітринами `active` (акаунти — лише сервісів `TRUST_PROVIDERS`: Google довіри
    не дає, картка 84). nums мають збігтися з тим, що дав `compute`. Рядки trust:
    бал інший чи рядка немає — бал і `at` події; вітрин не `active` — стерто."""
    if event.showcase is not None or event.refs or event.codes:
        _bad(state, event, "showcase, refs чи codes є")
        return
    active = {number for number, found in state.showcases.items() if found.state == _CREATED_STATE}
    accounts = Counter(
        showcase for showcase, provider in state.links if showcase in active and provider in TRUST_PROVIDERS
    )
    handshakes = [
        (request.from_showcase, request.to_showcase)
        for request in state.requests.values()
        if request.state == _REQUEST_CONFIRMED and request.from_showcase in active and request.to_showcase in active
    ]
    likes: list[tuple[str, str]] = []
    for number, liker in sorted(state.likes):
        request = state.requests.get(number)
        if request is None or request.from_showcase not in active or request.to_showcase not in active:
            continue
        likes.append((liker, request.to_showcase if liker == request.from_showcase else request.from_showcase))
    score = trust_compute(dict(accounts), handshakes, likes)
    values = {showcase: score.get(showcase, 0) for showcase in active}
    counted = {"showcases": len(values), "nonzero": sum(1 for value in values.values() if value > 0)}
    for name, value in counted.items():
        if event.nums.get(name) != value:
            _bad(state, event, f"nums.{name} не збігся з compute")
    for showcase in [showcase for showcase in state.trust if showcase not in values]:
        del state.trust[showcase]
    for showcase, value in values.items():
        known = state.trust.get(showcase)
        if known is None or known.value != value:
            state.trust[showcase] = Trust(value, event.at)


HANDLERS: dict[str, Callable[[State, Event], None]] = {
    EventType.OPS_MIGRATED: _nothing,
    EventType.CLIENT_REGISTERED: _client_registered,
    EventType.CLIENT_DISCONNECTED: _disconnected,
    EventType.SHOWCASE_DELETED: _showcase_deleted,
    EventType.SHOWCASE_MERGED: _showcase_merged,
    EventType.SHOWCASE_CREATED: _showcase_created,
    EventType.PASSKEY_ADDED: _nothing,
    EventType.TOKEN_ISSUED: _connected,
    EventType.TOKEN_REFRESHED: _nothing,  # пара вже підключена token.issued; нова пара token — та сама пара
    EventType.OPS_BACKDATED: _backdated,
    EventType.OPS_PROBE: _probe,
    EventType.VOCAB_LOADED: _vocab_loaded,
    EventType.TEXT_SCREENED: _text_screened,
    EventType.TEXT_ERASED: _text_erased,
    EventType.SETTING_CHANGED: _setting_changed,
    EventType.SEARCH_MADE: _nothing,  # пошук стану не несе; курсори `search_page` (і `idea_page`,
    # картка 76) — як token, не відтворюються
    EventType.REQUEST_SENT: _request_sent,
    EventType.REQUEST_ANSWERED: _request_answered,
    EventType.CHAT_POSTED: _chat_posted,
    EventType.REQUEST_CONFIRMED: _request_confirmed,
    EventType.ACQUAINTANCE_CONFIRMED: _acquaintance_confirmed,
    EventType.ACQUAINTANCE_LIKED: _acquaintance_liked,
    EventType.IDEA_ADDED: _idea_added,
    EventType.SUBSCRIPTION_CHANGED: _subscription_changed,
    EventType.IDEA_ARGUED: _idea_argued,
    EventType.VOTE_CAST: _vote_cast,
    EventType.IDEA_ACCEPTED: _idea_accepted,
    EventType.IDEA_DECLINED: _idea_declined,
    EventType.IDEA_WITHDRAWN: _idea_withdrawn,
    EventType.CARD_PUBLISHED: _card_published,
    EventType.CARD_WITHDRAWN: _card_withdrawn,
    EventType.CARD_STANDING: _card_standing,
    EventType.CARD_EXPIRED: _card_expired,
    EventType.NIGHT_RAN: _nothing,  # числа ночі стану не несуть
    EventType.TRUST_COMPUTED: _trust_computed,
    EventType.MATCH_FOUND: _nothing,  # збіг стану не несе: його рахує `news`
    EventType.CARD_REMOVED: _card_removed,
    EventType.TEXT_REMOVED: _text_removed,
    EventType.UPLOAD_ISSUED: _nothing,  # адреса — token, не відтворюється
    EventType.UPLOAD_USED: _upload_used,
    EventType.ACCOUNT_LINKED: _account_linked,
    EventType.ACCOUNT_UNLINKED: _account_unlinked,
}


def _events(conn: Connection) -> Iterator[Event]:
    with conn.cursor() as cursor:
        cursor.execute("SELECT seq, at, type, showcase, refs, codes, nums FROM event ORDER BY seq")
        for seq, at, type, showcase, refs, codes, nums in cursor:
            if not isinstance(seq, int) or not isinstance(at, datetime) or not isinstance(type, str):
                continue  # такий рядок уже назвав log.verify
            yield Event(
                seq,
                at,
                type,
                showcase if isinstance(showcase, str) else None,
                tuple(str(ref) for ref in refs) if isinstance(refs, list) else (),
                tuple(str(code) for code in codes) if isinstance(codes, list) else (),
                dict(nums) if isinstance(nums, dict) else {},
            )


def build(conn: Connection) -> State:
    """`State` з усіх рядків журналу за `seq`; тип без обробника — розбіжність, раз на тип."""
    state = State()
    missing = [type.value for type in EventType if type.value not in HANDLERS]
    for event in _events(conn):
        state.events += 1
        handler = HANDLERS.get(event.type)
        if handler is None:
            if event.type not in missing:
                missing.append(event.type)
            continue
        handler(state, event)
    state.diffs[:0] = [Diff("подія", type, "без обробника") for type in missing]
    return state


def _presence(table: str, known: set[str], live: set[str]) -> list[Diff]:
    return [Diff(table, number, "лише в журналі") for number in sorted(known - live)] + [
        Diff(table, number, "лише в таблиці") for number in sorted(live - known)
    ]


def _showcases(conn: Connection, state: State) -> list[Diff]:
    live = {
        str(row[0]): row[1:]
        for row in conn.execute("SELECT id, state, created_at, probe, merged_into FROM showcase").fetchall()
    }
    diffs = _presence("showcase", set(state.showcases), set(live))
    for number, expected in sorted(state.showcases.items()):
        if number not in live:
            continue
        live_state, created_at, probe, merged_into = live[number]
        if live_state != expected.state:
            diffs.append(Diff("showcase", number, "state"))
        if merged_into != expected.merged_into:
            diffs.append(Diff("showcase", number, "merged_into"))
        if probe is not expected.probe:
            diffs.append(Diff("showcase", number, "probe"))
        if not isinstance(created_at, datetime) or abs(created_at - expected.created_at) >= TIME_TOLERANCE:
            diffs.append(Diff("showcase", number, "created_at"))
    return diffs


def _clients(conn: Connection, state: State) -> list[Diff]:
    live = {str(row[0]): row[1:] for row in conn.execute("SELECT id, kind, state FROM client").fetchall()}
    diffs = _presence("client", set(state.clients), set(live))
    for number, expected in sorted(state.clients.items()):
        if number not in live:
            continue
        kind, live_state = live[number]
        if kind != expected.kind:
            diffs.append(Diff("client", number, "kind"))
        if live_state != expected.state:
            diffs.append(Diff("client", number, "state"))
    return diffs


def _pairs(conn: Connection, state: State) -> list[Diff]:
    """Пара підключена в базі, якщо має невідкликаний token kind access, refresh чи key; хеші й строки — ні."""
    rows = conn.execute(
        "SELECT DISTINCT showcase, client FROM token"
        " WHERE kind = ANY(%s) AND revoked_at IS NULL AND showcase IS NOT NULL AND client IS NOT NULL",
        (list(_CONNECTING),),
    ).fetchall()
    live = {f"{row[0]} {row[1]}" for row in rows}
    known = {f"{showcase} {client}" for (showcase, client), connected in state.pairs.items() if connected}
    return _presence("пара", known, live)


def _codes(conn: Connection, state: State) -> list[Diff]:
    """Словник: які коди є і version кожного; назви не порівнюються."""
    live = {str(row[0]): row[1] for row in conn.execute("SELECT code, version FROM code").fetchall()}
    diffs = _presence("code", set(state.codes), set(live))
    for code, version in sorted(state.codes.items()):
        if code in live and live[code] != version:
            diffs.append(Diff("code", code, "version"))
    return diffs


def _texts(conn: Connection, state: State) -> list[Diff]:
    """Слова й малюнки людей: id, showcase, kind, state, at, lang, card; самих слів, назви об'єкта й вердикту не
    порівнює."""
    rows = conn.execute("SELECT id, showcase, kind, state, at, lang, card FROM human_text").fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    diffs = _presence("human_text", set(state.texts), set(live))
    for number, expected in sorted(state.texts.items()):
        if number not in live:
            continue
        showcase, kind, live_state, at, lang, card = live[number]
        if showcase != expected.showcase:
            diffs.append(Diff("human_text", number, "showcase"))
        if kind != expected.kind:
            diffs.append(Diff("human_text", number, "kind"))
        if live_state != expected.state:
            diffs.append(Diff("human_text", number, "state"))
        if not isinstance(at, datetime) or abs(at - expected.at) >= TIME_TOLERANCE:
            diffs.append(Diff("human_text", number, "at"))
        if lang != expected.lang:
            diffs.append(Diff("human_text", number, "lang"))
        if card != expected.card:
            diffs.append(Diff("human_text", number, "card"))
    return diffs


def _settings(conn: Connection, state: State) -> list[Diff]:
    """Історичні налаштування (до картки 73; таблиці `lever` і `setting` лишились, нових версій ніхто не пише):
    які версії є і value, by, idea, at кожної."""
    rows = conn.execute("SELECT lever, version, value, by, idea, at FROM setting").fetchall()
    live = {f"{row[0]} {row[1]}": row[2:] for row in rows}
    known = {f"{lever} {version}": found for (lever, version), found in state.settings.items()}
    diffs = _presence("setting", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        value, by, idea, at = live[number]
        if value != expected.value or isinstance(value, bool):
            diffs.append(Diff("setting", number, "value"))
        if by != expected.by:
            diffs.append(Diff("setting", number, "by"))
        if idea != expected.idea:
            diffs.append(Diff("setting", number, "idea"))
        if not isinstance(at, datetime) or abs(at - expected.at) >= TIME_TOLERANCE:
            diffs.append(Diff("setting", number, "at"))
    return diffs


def _subscriptions(conn: Connection, state: State) -> list[Diff]:
    """Підписки: які пари (вітрина, тема) є і `at` кожної."""
    rows = conn.execute("SELECT showcase, topic, at FROM subscription").fetchall()
    live = {f"{row[0]} {row[1]}": row[2] for row in rows}
    known = {f"{showcase} {topic}": at for (showcase, topic), at in state.subscriptions.items()}
    diffs = _presence("subscription", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        at = live[number]
        if not isinstance(at, datetime) or abs(at - expected) >= TIME_TOLERANCE:
            diffs.append(Diff("subscription", number, "at"))
    return diffs


def _ideas(conn: Connection, state: State) -> list[Diff]:
    """Ідеї: number, showcase, topic, lever, value, words, lang (з human_text), version_of, combines, state,
    created_at."""
    rows = conn.execute(
        "SELECT i.number, i.showcase, i.topic, i.lever, i.value, i.words, t.lang, i.version_of, i.combines, i.state,"
        " i.created_at FROM idea i LEFT JOIN human_text t ON t.id = i.words"
    ).fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    known = {str(number): found for number, found in state.ideas.items()}
    diffs = _presence("idea", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        showcase, topic, lever, value, words, lang, version_of, combines, idea_state, created_at = live[number]
        checks = {
            "showcase": showcase == expected.showcase,
            "topic": topic == expected.topic,
            "lever": lever == expected.lever,
            "value": value == expected.value and not isinstance(value, bool),
            "words": words == expected.words,
            "lang": lang == expected.lang,
            "version_of": version_of == expected.version_of,
            "combines": combines == expected.combines,
            "state": idea_state == expected.state,
            "created_at": isinstance(created_at, datetime)
            and abs(created_at - expected.created_at) < TIME_TOLERANCE,
        }
        diffs.extend(Diff("idea", number, name) for name, same in checks.items() if not same)
    return diffs


def _arguments(conn: Connection, state: State) -> list[Diff]:
    """Аргументи: які трійки (ідея, вітрина, сторона) є і words, lang, at кожної."""
    rows = conn.execute("SELECT idea, showcase, side, words, lang, at FROM argument").fetchall()
    live = {f"{row[0]} {row[1]} {row[2]}": row[3:] for row in rows}
    known = {f"{idea} {showcase} {side}": found for (idea, showcase, side), found in state.arguments.items()}
    diffs = _presence("argument", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        words, lang, at = live[number]
        if words != expected.words:
            diffs.append(Diff("argument", number, "words"))
        if lang != expected.lang:
            diffs.append(Diff("argument", number, "lang"))
        if not isinstance(at, datetime) or abs(at - expected.at) >= TIME_TOLERANCE:
            diffs.append(Diff("argument", number, "at"))
    return diffs


def _votes(conn: Connection, state: State) -> list[Diff]:
    """Голоси: які пари (ідея, вітрина) є і side, by, at кожної."""
    rows = conn.execute("SELECT idea, showcase, side, by, at FROM vote").fetchall()
    live = {f"{row[0]} {row[1]}": row[2:] for row in rows}
    known = {f"{idea} {showcase}": found for (idea, showcase), found in state.votes.items()}
    diffs = _presence("vote", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        side, by, at = live[number]
        if side != expected.side:
            diffs.append(Diff("vote", number, "side"))
        if by != expected.by:
            diffs.append(Diff("vote", number, "by"))
        if not isinstance(at, datetime) or abs(at - expected.at) >= TIME_TOLERANCE:
            diffs.append(Diff("vote", number, "at"))
    return diffs


def _close(at: object, expected: datetime) -> bool:
    return isinstance(at, datetime) and abs(at - expected) < TIME_TOLERANCE


def _cards(conn: Connection, state: State) -> list[Diff]:
    """Картки: id, showcase, kind, words, lang, langs, country, term, created_at, expires_at, state, standing,
    removed_for."""
    rows = conn.execute(
        "SELECT id, showcase, kind, words, lang, langs, country, term, created_at, expires_at, state, standing,"
        " removed_for FROM card"
    ).fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    diffs = _presence("card", set(state.cards), set(live))
    for number, expected in sorted(state.cards.items()):
        if number not in live:
            continue
        (
            showcase,
            kind,
            words,
            lang,
            langs,
            country,
            term,
            created_at,
            expires_at,
            card_state,
            standing,
            removed_for,
        ) = live[number]
        checks = {
            "showcase": showcase == expected.showcase,
            "kind": kind == expected.kind,
            "words": words == expected.words,
            "lang": lang == expected.lang,
            "langs": langs == expected.langs,
            "country": country == expected.country,
            "term": term == expected.term and not isinstance(term, bool),
            "created_at": _close(created_at, expected.created_at),
            "expires_at": _close(expires_at, expected.expires_at),
            "state": card_state == expected.state,
            "standing": standing is expected.standing,
            "removed_for": removed_for == expected.removed_for,
        }
        diffs.extend(Diff("card", number, name) for name, same in checks.items() if not same)
    return diffs


def _requests(conn: Connection, state: State) -> list[Diff]:
    """Запити на знайомство (картка 51): id, from_card, to_card, from_showcase, to_showcase, words, state,
    created_at; з карткою 52 — answered_at і answer_words."""
    rows = conn.execute(
        "SELECT id, from_card, to_card, from_showcase, to_showcase, words, state, created_at, answered_at,"
        " answer_words FROM request"
    ).fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    diffs = _presence("request", set(state.requests), set(live))
    for number, expected in sorted(state.requests.items()):
        if number not in live:
            continue
        from_card, to_card, from_showcase, to_showcase, words, request_state, created_at, answered_at, answer_words = (
            live[number]
        )
        checks = {
            "from_card": from_card == expected.from_card,
            "to_card": to_card == expected.to_card,
            "from_showcase": from_showcase == expected.from_showcase,
            "to_showcase": to_showcase == expected.to_showcase,
            "words": words == expected.words,
            "state": request_state == expected.state,
            "created_at": _close(created_at, expected.created_at),
            "answered_at": (
                answered_at is None if expected.answered_at is None else _close(answered_at, expected.answered_at)
            ),
            "answer_words": answer_words == expected.answer_words,
        }
        diffs.extend(Diff("request", number, name) for name, same in checks.items() if not same)
    return diffs


def _messages(conn: Connection, state: State) -> list[Diff]:
    """Повідомлення чату (картка 53): за h- слів — request, showcase, at (`id` — bigserial, з журналу не
    відтворюється)."""
    rows = conn.execute("SELECT human_text, request, showcase, at FROM chat_message").fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    diffs = _presence("chat_message", set(state.messages), set(live))
    for words, expected in sorted(state.messages.items()):
        if words not in live:
            continue
        request, showcase, at = live[words]
        checks = {
            "request": request == expected.request,
            "showcase": showcase == expected.showcase,
            "at": _close(at, expected.at),
        }
        diffs.extend(Diff("chat_message", words, name) for name, same in checks.items() if not same)
    return diffs


def _confirmations(conn: Connection, state: State) -> list[Diff]:
    """Підтвердження знайомства (картка 54): за (request, showcase) — met, words, liked, at; ще — кожен лайк сторони
    запиту `confirmed` має свою подію acquaintance.liked (рядка лайку окремо немає)."""
    rows = conn.execute("SELECT request, showcase, met, words, liked, at FROM confirmation").fetchall()
    live = {f"{row[0]} {row[1]}": row[2:] for row in rows}
    known = {f"{number} {side}": found for (number, side), found in state.confirmations.items()}
    diffs = _presence("confirmation", set(known), set(live))
    for key, expected in sorted(known.items()):
        if key not in live:
            continue
        met, words, liked, at = live[key]
        checks = {
            "met": met is expected.met,
            "words": words == expected.words,
            "liked": liked is expected.liked,
            "at": _close(at, expected.at),
        }
        diffs.extend(Diff("confirmation", key, name) for name, same in checks.items() if not same)
    for (number, side), found in sorted(state.confirmations.items()):
        request = state.requests.get(number)
        confirmed = request is not None and request.state == _REQUEST_CONFIRMED
        if found.liked and confirmed and (number, side) not in state.likes:
            diffs.append(Diff("acquaintance.liked", f"{number} {side}", "лайку немає в журналі"))
    return diffs


def _links(conn: Connection, state: State) -> list[Diff]:
    """Підключені акаунти (картка 74): за (вітрина, сервіс) — key і at."""
    rows = conn.execute("SELECT showcase, provider, key, at FROM account_link").fetchall()
    live = {f"{row[0]} {row[1]}": row[2:] for row in rows}
    known = {f"{showcase} {provider}": found for (showcase, provider), found in state.links.items()}
    diffs = _presence("account_link", set(known), set(live))
    for number, expected in sorted(known.items()):
        if number not in live:
            continue
        key, at = live[number]
        checks = {"key": key == expected.key, "at": _close(at, expected.at)}
        diffs.extend(Diff("account_link", number, name) for name, same in checks.items() if not same)
    return diffs


def _trusts(conn: Connection, state: State) -> list[Diff]:
    """Довіра (картка 55): за вітриною — value і at (час trust.computed, що дав цей бал)."""
    rows = conn.execute("SELECT showcase, value, at FROM trust").fetchall()
    live = {str(row[0]): row[1:] for row in rows}
    diffs = _presence("trust", set(state.trust), set(live))
    for number, expected in sorted(state.trust.items()):
        if number not in live:
            continue
        value, at = live[number]
        checks = {
            "value": value == expected.value and not isinstance(value, bool),
            "at": _close(at, expected.at),
        }
        diffs.extend(Diff("trust", number, name) for name, same in checks.items() if not same)
    return diffs


TABLES: tuple[Callable[[Connection, State], list[Diff]], ...] = (
    _showcases,
    _clients,
    _pairs,
    _codes,
    _texts,
    _settings,
    _subscriptions,
    _ideas,
    _arguments,
    _votes,
    _cards,
    _requests,
    _messages,
    _confirmations,
    _links,
    _trusts,
)


def compare(conn: Connection, state: State) -> list[Diff]:
    """Розбіжності подій, тоді кожної таблиці з `TABLES`."""
    diffs = list(state.diffs)
    for table in TABLES:
        diffs.extend(table(conn, state))
    return diffs
