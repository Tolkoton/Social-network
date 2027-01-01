"""Сталі — лише тут (Docs/conventions.md, «Сталі»): числа власника, межі сервісів Google і теми Майстерні.

Своїх обмежень, порогів, строків і денних меж система не має (власник 2026-12-28, Docs/answers.md; картка 73).
Важелів немає: потрібне число — стала тут; зміну, яку прийняла Майстерня, робить нова картка.
"""

# Числа власника (Docs/answers.md): 10 вітрин на сторінку видачі й поріг схожості за змістом у відсотках, нижче якого
# видача закінчується («до якогось трешхолду»; старт 50); вага рукостискання й лайка в довірі.
SEARCH_PAGE = 10
SEARCH_FLOOR = 50
# Підсумок результату пошуку (власник 2026-12-28: «заголовок, короткий підсумок, і решта треба клацнути»; картка 42):
# перші слова тексту в `member_text`, обрізані по слову до стількох знаків разом із «…». Це вигляд видачі, а не межа
# тексту: повний текст людина бачить за `view_link`.
SUMMARY_CHARS = 200
# Довіра (картка 55, `rep/trust.py`; Docs/architecture.md, «Як рахується репутація»): рукостискання з тим, хто має
# довіру, — `REP_HANDSHAKE`, лайк від такого — `REP_LIKE` (числа власника); кожен підключений акаунт (один на сервіс,
# тож до чотирьох) — `REP_ACCOUNT` (картка 55).
REP_HANDSHAKE = 1
REP_LIKE = 5
REP_ACCOUNT = 1

# Сторінка картки на відкритому сайті (картка 66; Docs/architecture.md, «Сторінка вітрини»): стартові сталі вигляду
# сторінки, не межі тексту людини. `<title>` — назва виду й перші слова до `TITLE_CHARS` знаків (перед назвою сайту),
# description — до `DESCRIPTION_CHARS`; схожих — до `SIMILAR_MAX`, кожна з уривком до `EXCERPT_CHARS` знаків.
# Правило `noindex` (сторінка лишається на сайті, у пошук не йде): текст коротший за `TEXT_MIN_CHARS` або є старша
# картка іншої вітрини того самого виду зі схожістю за змістом від `DUPLICATE_MIN` (0–100, як у `search`).
TITLE_CHARS = 60
DESCRIPTION_CHARS = 155
SIMILAR_MAX = 6
EXCERPT_CHARS = 200
TEXT_MIN_CHARS = 80
DUPLICATE_MIN = 97
# Сторінка виду (картка 67; Docs/architecture.md, «Сторінки видів»): стартові сталі вигляду, не важелі. На сторінці —
# до `KIND_FRESH` найновіших карток виду (старіші — лише через sitemap); правило `index` — коли карток виду не менше
# `KIND_MIN_CARDS`, інакше `noindex` (сторінка є на сайті в обох випадках).
KIND_FRESH = 50
KIND_MIN_CARDS = 10
# Майстерня на сайті (картка 68): на `/workshop` — до `WORKSHOP_DECISIONS` останніх рішень оператора (стартова стала
# вигляду картки 68, не межа).
WORKSHOP_DECISIONS = 10
# Скринька запитів (картка 52, `inbox`): до стількох найновіших запитів у кожен бік — стала вигляду відповіді з опису
# картки, не межа запитів: запитів може бути скільки завгодно.
INBOX_NEWEST = 50
# Межа sitemap (https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap): «50,000 URLs» в
# одному файлі; понад — лише найновіші за lastmod, у записі будівника `sitemap` — `full`.
SITEMAP_MAX_URLS = 50_000

# Межі Model Armor (https://docs.cloud.google.com/model-armor/quotas, «Token system limits» і «File size system
# limit»): текст — до 65,536 tokens, «approximately 262,144 characters»; фільтр, якому текст задовгий, Model Armor
# пропускає (EXECUTION_SKIPPED), і `guard/armor.py` вважає це «не пройшло» (`skipped`). Малюнок —
# https://docs.cloud.google.com/model-armor/screen-images: «Each standalone image must be 4 MB or smaller»; більший
# Model Armor пропускає без перевірки, тож сервер його не бере (картка 44). Що таке MB, Google не каже: беремо
# 1 MB = 1 000 000 байтів — менше з двох прочитань, тож файл у межі Google за будь-якого з них.
ARMOR_MAX_CHARS = 262_144
ARMOR_MAX_IMAGE_MB = 4
ARMOR_MAX_IMAGE_BYTES = ARMOR_MAX_IMAGE_MB * 1_000_000

# Строки картки в днях (Docs/architecture.md, «Картка»): їх видає `vocab` і читає `card_publish`.
CARD_TERMS = (30, 90, 180)
# Скільки хвилин діє вхід на сторінки під ключем від останньої дії (Docs/page-words.md, «Вхід на сторінки під
# ключем»; картка 18): безпека входу.
PAGE_SESSION_MINUTES = 60

# Теми Майстерні: код і назва English (назви йдуть на сервер). Засів — `workshop/topics.py: seed` у `vn db migrate`.
# Порядок — той, у якому теми віддають `topics` і Майстерня на сайті: питання довіри першим (власник 2027-01-01,
# картка 83).
TOPICS = {
    "w.reputation": "Reputation",
    "w.search": "Search",
    "w.people": "Finding people",
    "w.showcases": "Points of interest and topics",
}
