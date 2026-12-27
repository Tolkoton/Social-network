"""Стартові числа й сталі — лише тут (Docs/conventions.md, «Налаштування»); у важелі їх переводять картки."""

# Скільки днів діє token від останнього візиту (Docs/architecture.md, «Ліміти й гроші»); важіль `v.token_days` — картка 23.
TOKEN_DAYS = 90
# Скільки знаків у словах людини (Docs/architecture.md, «Ліміти й гроші»); важіль `v.words_chars` — картка 25.
WORDS_CHARS = 2000
# Строки картки в днях (Docs/architecture.md, «Ліміти й гроші»): не важіль; їх видає `vocab` і читає `card_publish`.
CARD_TERMS = (30, 90, 180)
