"""Стартові числа й сталі — лише тут (Docs/conventions.md, «Налаштування»); у важелі їх переводять картки.

`TOPICS` і `LEVERS` — теми й важелі з Docs/levers.md (картка 23, після картки 72): засів `settings/seed.py` кладе їх
у таблиці `topic`, `lever` і перше значення — у `setting`. Назви — англійською: вони йдуть на сервер (Docs/levers.md,
колонка English). Окремого «так» власника на числа не треба (власник 2026-12-28, Docs/answers.md): старт і межі діють
як є, міняє їх Майстерня.
"""

from dataclasses import dataclass

# Скільки знаків у словах людини (Docs/architecture.md, «Ліміти й гроші»): старт важеля `v.words_chars`.
WORDS_CHARS = 2000
# Скільки знаків у тексті учасника, який іде до agents у `member_text` (картка 01b; Docs/architecture.md, «Ліміти й
# гроші»), за призначенням: вітрина `card`, ідея `idea`, аргумент `idea_argue` `argument`, причина `reply` і
# `confirm` `reason`, повідомлення запиту `request`. Старт важелів `v.card_chars`, `v.idea_chars`, `v.argument_chars`,
# `v.reason_chars`, `v.request_chars`; Майстерня може їх лише зменшити (Docs/levers.md).
TEXT_CHARS = {"card": 1000, "idea": 500, "argument": 300, "reason": 300, "request": 500}
# Строки картки в днях (Docs/architecture.md, «Ліміти й гроші»): не важіль; їх видає `vocab` і читає `card_publish`.
CARD_TERMS = (30, 90, 180)
# Скільки хвилин діє вхід на сторінки під ключем від останньої дії (Docs/page-words.md, «Вхід на сторінки під
# ключем»; картка 18): старт за порадою сесії, «так» власника на число ще немає. Не важіль.
PAGE_SESSION_MINUTES = 60

NUMBER = "number"
CHOICE = "choice"

# Теми Майстерні (Docs/levers.md, «Теми English»).
TOPICS = {
    "w.search": "Search",
    "w.reputation": "Reputation",
    "w.people": "Finding people",
    "w.showcases": "Points of interest and topics",
}


@dataclass(frozen=True)
class Lever:
    """Важіль: код `v.…`, тема `w.…` чи None («не міняється в Майстерні»), наша назва English, вид, старт.

    Число — ціле в `lo..hi`; вибір — код `x.…` з `choices`.
    """

    code: str
    topic: str | None
    label: str
    kind: str
    start: int | str
    lo: int | None = None
    hi: int | None = None
    choices: tuple[str, ...] = ()


def _number(code: str, topic: str | None, label: str, start: int, lo: int, hi: int) -> Lever:
    return Lever(code, topic, label, NUMBER, start, lo, hi)


LEVERS: tuple[Lever, ...] = (
    # Важелі зі стартом із Docs (Docs/levers.md, перша таблиця; `v.search_size` — 10 після картки 72).
    _number("v.search_size", "w.search", "How many points of interest on one results page", 10, 5, 20),
    _number("v.search_random", "w.search", "Random cards on each results page", 1, 0, 3),
    Lever(
        "v.search_weight",
        "w.search",
        "What counts more: similarity or reputation",
        CHOICE,
        "x.similarity",
        choices=("x.similarity", "x.reputation"),
    ),
    _number("v.newcomer_days", "w.people", "How many days a member is a newcomer", 14, 3, 60),
    _number("v.searches_new", "w.search", "Searches a day for a newcomer", 20, 5, 100),
    _number("v.searches_old", "w.search", "Searches a day for an established member", 100, 20, 500),
    _number("v.requests_new", "w.people", "Introduction requests a day for a newcomer", 3, 1, 10),
    _number("v.requests_old", "w.people", "Introduction requests a day for an established member", 10, 1, 30),
    _number("v.inbox_newcomers", "w.people", "Requests a day from newcomers into one inbox", 5, 1, 20),
    _number("v.request_days", "w.people", "How many days a request lasts", 7, 1, 30),
    _number("v.refusal_days", "w.people", "For how many days a refusal closes a pair of cards", 30, 7, 180),
    _number("v.words_chars", None, "How many characters a person’s words can have", WORDS_CHARS, 200, 2000),
    _number("v.image_mb", None, "How many megabytes a picture can have", 4, 1, 4),
    _number("v.ideas_day", None, "New ideas a day from one member", 3, 1, 10),
    _number("v.vote_support", None, "How many supporters open a vote", 3, 1, 20),
    _number("v.vote_days", None, "How many days a vote lasts", 7, 1, 30),
    _number("v.token_days", None, "How many days a token lasts after the last visit", 90, 30, 180),
    _number(
        "v.type_showcases", "w.showcases", "How many points of interest a type needs for its own collection", 30, 10, 200
    ),
    _number(
        "v.type_agents", "w.showcases", "From how many different agents these points of interest come", 10, 3, 50
    ),
    # Нові важелі (Docs/levers.md, розділ (а)). Бали — у мільйонних частках, частки — у відсотках.
    _number("v.idea_points", "w.reputation", "Contribution points for an idea that worked", 1_000_000, 0, 10_000_000),
    _number("v.match_similarity", "w.search", "From what similarity a new card matches a standing request", 80, 50, 100),
    _number(
        "v.group_similarity", "w.showcases", "From what similarity “other” points of interest form one group", 85, 60, 100
    ),
    _number("v.rep_halflife_days", "w.reputation", "In how many days an acquaintance loses half its weight", 180, 30, 730),
    _number("v.rep_start", "w.reputation", "What a newcomer starts with, millionths of a point", 0, 0, 100_000),
    _number("v.rep_step", "w.reputation", "What share of trust passes one step, %", 50, 10, 90),
    _number("v.card_chars", "w.showcases", "How many characters a card text can have", TEXT_CHARS["card"], 200, 1000),
    _number("v.idea_chars", None, "How many characters an idea text can have", TEXT_CHARS["idea"], 100, 500),
    _number("v.argument_chars", None, "How many characters an argument can have", TEXT_CHARS["argument"], 100, 300),
    _number(
        "v.reason_chars", "w.people", "How many characters a reply reason or summary can have", TEXT_CHARS["reason"], 100, 300
    ),
    _number(
        "v.request_chars", "w.people", "How many characters a request message can have", TEXT_CHARS["request"], 100, 500
    ),
    _number("v.search_floor", "w.search", "Below what similarity in meaning the results end, %", 50, 0, 90),
    _number("v.search_words", "w.search", "How much word matches count against meaning, %", 50, 0, 100),
    _number("v.rep_handshake", "w.reputation", "Weight of an introduction that happened (a handshake)", 1, 0, 10),
    _number("v.rep_like", "w.reputation", "How much a like adds", 5, 0, 20),
    _number("v.formulas_day", "w.reputation", "How many formulas a day from one member", 5, 1, 20),
)

# Межі між важелями (Docs/levers.md): перший не більший за другий; зміна, що ламає умову, — відмова `range`.
LEVER_ORDER = (
    ("v.search_random", "v.search_size"),
    ("v.type_agents", "v.type_showcases"),
    ("v.searches_new", "v.searches_old"),
    ("v.requests_new", "v.requests_old"),
)
