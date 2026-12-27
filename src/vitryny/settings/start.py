"""Стартові числа й сталі — лише тут (Docs/conventions.md, «Налаштування»); у важелі їх переводять картки."""

# Скільки днів діє token від останнього візиту (Docs/architecture.md, «Ліміти й гроші»); важіль `v.token_days` — картка 23.
TOKEN_DAYS = 90
# Скільки знаків у словах людини (Docs/architecture.md, «Ліміти й гроші»); важіль `v.words_chars` — картка 25.
WORDS_CHARS = 2000
# Скільки знаків у тексті учасника, який іде до agents у `member_text` (картка 01b; Docs/architecture.md, «Ліміти й
# гроші»), за призначенням: вітрина `card`, ідея `idea`, аргумент `idea_argue` `argument`, причина `reply` і
# `confirm` `reason`, повідомлення запиту `request`. Важелі — `v.card_chars`, `v.idea_chars`, `v.argument_chars`,
# `v.reason_chars`, `v.request_chars` (картка 23); Майстерня може їх лише зменшити (Docs/levers.md).
TEXT_CHARS = {"card": 1000, "idea": 500, "argument": 300, "reason": 300, "request": 500}
# Строки картки в днях (Docs/architecture.md, «Ліміти й гроші»): не важіль; їх видає `vocab` і читає `card_publish`.
CARD_TERMS = (30, 90, 180)
# Скільки хвилин діє вхід на сторінки під ключем від останньої дії (Docs/page-words.md, «Вхід на сторінки під
# ключем»; картка 18): старт за порадою сесії, «так» власника на число ще немає. Не важіль.
PAGE_SESSION_MINUTES = 60
