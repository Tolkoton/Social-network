# Важелі, межі й сталі

Стан: стартові числа; окремого «так» власника не треба (Docs/answers.md, 2026-12-28); міняє Майстерня в межах. Засіяно в спільну базу (картка 23, 2026-12-28): 4 теми й усі 35 важелів цього файла — `settings/start.py: TOPICS`, `LEVERS`. Важелі з межами йдуть у таблицю `lever`, стартові числа й сталі — у `settings/start.py` (Docs/conventions.md, «Налаштування»).

Мова: колонка **English** і назви тем English ідуть на сервер; українська — переклад для власника (картка 10c, власник 2026-12-27: «на серваку воно має бути англійською для людей»). Англійські назви написали ми.

Позначки: **з Docs** — число чи назва дослівно з Docs/architecture.md («Ліміти й гроші», «Як працює пошук», «Власні вітрини», «Теми й перші важелі», «Вхід через OAuth»); **наша** — написали ми.

Теми: `w.search` «Пошук», `w.reputation` «Репутація», `w.people` «Як знаходити людей», `w.showcases` «Вітрини й теми».
Теми English: `w.search` «Search», `w.reputation` «Reputation», `w.people` «Finding people», `w.showcases` «Points of interest and topics» (наша).
Усі важелі-числа цілі. Найменше й найбільше — усі наші.

## Важелі зі стартом із Docs

| Код | Старт | Найменше | Найбільше | Наша назва | English | Тема |
| --- | --- | --- | --- | --- | --- | --- |
| `v.search_size` | 10 (з Docs) | 5 | 20 | Скільки вітрин на одній сторінці видачі (наша) | How many points of interest on one results page | `w.search` |
| `v.search_random` | 1 (з Docs) | 0 | 3 | Випадкові картки на одній сторінці видачі (наша) | Random cards on each results page | `w.search` |
| `v.search_weight` | «схожість», `x.similarity` (наша) | вибір: `x.similarity` чи `x.reputation` | — | Що важить більше: схожість чи репутація (з Docs) | What counts more: similarity or reputation | `w.search` |
| `v.newcomer_days` | 14 (з Docs) | 3 | 60 | Скільки днів вітрина — новачок (наша) | How many days a member is a newcomer | `w.people` |
| `v.searches_new` | 20 (з Docs) | 5 | 100 | Пошуків на день у новачка (наша) | Searches a day for a newcomer | `w.search` |
| `v.searches_old` | 100 (з Docs) | 20 | 500 | Пошуків на день у старшої вітрини (наша) | Searches a day for an established member | `w.search` |
| `v.requests_new` | 3 (з Docs) | 1 | 10 | Запитів на знайомство на день у новачка (наша) | Introduction requests a day for a newcomer | `w.people` |
| `v.requests_old` | 10 (з Docs) | 1 | 30 | Запитів на знайомство на день у старшої вітрини (наша) | Introduction requests a day for an established member | `w.people` |
| `v.inbox_newcomers` | 5 (з Docs) | 1 | 20 | Запитів на день від новачків в одну скриньку (наша) | Requests a day from newcomers into one inbox | `w.people` |
| `v.request_days` | 7 (з Docs) | 1 | 30 | Скільки днів живе запит (наша) | How many days a request lasts | `w.people` |
| `v.refusal_days` | 30 (з Docs) | 7 | 180 | На скільки днів відмова закриває пару карток (наша) | For how many days a refusal closes a pair of cards | `w.people` |
| `v.words_chars` | 2000 (з Docs) | 200 | 2000 | Скільки знаків у словах людини (наша) | How many characters a person’s words can have | не міняється в Майстерні |
| `v.image_mb` | 4 (з Docs) | 1 | 4 | Скільки мегабайтів у малюнку (наша) | How many megabytes a picture can have | не міняється в Майстерні |
| `v.ideas_day` | 3 (з Docs) | 1 | 10 | Нових ідей на день від однієї вітрини (наша) | New ideas a day from one member | не міняється в Майстерні |
| `v.vote_support` | 3 (з Docs) | 1 | 20 | Скільки підтримок відкриває голосування (наша) | How many supporters open a vote | не міняється в Майстерні |
| `v.vote_days` | 7 (з Docs) | 1 | 30 | Скільки днів триває голосування (наша) | How many days a vote lasts | не міняється в Майстерні |
| `v.token_days` | 90 (з Docs) | 30 | 180 | Скільки днів діє token від останнього візиту (наша) | How many days a token lasts after the last visit | не міняється в Майстерні |
| `v.type_showcases` | 30 (з Docs) | 10 | 200 | Скільки вітрин потрібно типу для окремої колекції (наша) | How many points of interest a type needs for its own collection | `w.showcases` |
| `v.type_agents` | 10 (з Docs) | 3 | 50 | Від скількох різних agents ці вітрини (наша) | From how many different agents these points of interest come | `w.showcases` |

Чому «не міняється в Майстерні»:
- `v.words_chars`, `v.image_mb` — частина захисту від prompt injection (перший і другий замки), а його голосуванням не міняють (Docs/architecture.md, «Голоси»). `v.image_mb` не вище 4: більший файл Model Armor пропускає без перевірки. `v.words_chars` не вище 2000: довший текст — більше місця для атаки й дорожча перевірка.
- `v.ideas_day`, `v.vote_support`, `v.vote_days` — правила самої Майстерні: голосуванням не можна міняти саме голосування.
- `v.token_days` — доступ до вітрини; довший строк — довше живе вкрадений token.

Межі між важелями (наші): `v.search_random` не більше за `v.search_size`; `v.type_agents` не більше за `v.type_showcases`; `v.searches_new` не більше за `v.searches_old`; `v.requests_new` не більше за `v.requests_old`. Ідея, яка ламає цю умову, дає відмову `range`.

## Числа й визначення, яких у Docs немає

Стартовий вибір `v.search_weight` — **схожість**. Чому так: на старті в `rep/1` майже всі, крім знайомих оператора, мають нуль (Docs/architecture.md, «Як рахується репутація»), тож репутація як головна вага сховала б майже всіх.

### (а) Нові важелі

Бали — у мільйонних частках, як бал `rep/1` (у кореня 1 000 000). Частка — у відсотках.

| Код | Старт | Найменше | Найбільше | Наша назва | English | Тема | Чому так |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `v.idea_points` | 1 000 000 | 0 | 10 000 000 | Бали внеску за ідею, що запрацювала (картка 35) | Contribution points for an idea that worked | `w.reputation` | Один цілий бал за ідею легко рахувати; Майстерня може зробити внесок вагомішим чи легшим |
| `v.match_similarity` | 80 | 50 | 100 | Від якої схожості нова картка — збіг із постійним запитом (картка 43) | From what similarity a new card matches a standing request | `w.search` | Схожість 82 у прикладі з Docs — уже «найближча людина»; нижче за 80 постійний запит будив би людину зайвими збігами |
| `v.group_similarity` | 85 | 60 | 100 | Від якої схожості вітрини «інше» — одна група (картка 46) | From what similarity “other” points of interest form one group | `w.showcases` | Групі оператор дає одну назву, тож у ній мають бути вітрини однієї теми — поріг вищий, ніж для збігу |
| `v.rep_halflife_days` | 180 | 30 | 730 | За скільки днів знайомство слабшає вдвічі — параметр rep/1 | In how many days an acquaintance loses half its weight | `w.reputation` | Пів року: торішнє знайомство важить чверть, а свіже не мусить повторюватися щомісяця |
| `v.rep_start` | 0 | 0 | 100 000 | З чого починає новачок, мільйонних бала — параметр rep/1 | What a newcomer starts with, millionths of a point | `w.reputation` | Нуль — як у Docs: ферма й нова чесна пара мають нуль, доки не знайомі з відомими; будь-який старт більший за нуль ферма множить новими номерами |
| `v.rep_step` | 50 | 10 | 90 | Яка частка довіри проходить один крок, % — параметр rep/1 | What share of trust passes one step, % | `w.reputation` | Половина на крок: знайомий оператора має половину, знайомий знайомого — чверть; ферма далеко від кореня отримує майже нуль |
| `v.card_chars` | 1000 | 200 | 1000 | Скільки знаків у тексті вітрини (картка 01b) | How many characters a card text can have | `w.showcases` | Вітрина — коротко про себе; довший текст — більше місця для атаки. Майстерня може лише зменшити: захист голосуванням не послаблюється |
| `v.idea_chars` | 500 | 100 | 500 | Скільки знаків у тексті ідеї (картка 01b) | How many characters an idea text can have | не міняється в Майстерні | Ідея — одна думка; правило самої Майстерні, як `v.ideas_day` |
| `v.argument_chars` | 300 | 100 | 300 | Скільки знаків в аргументі (`idea_argue`, картка 01b) | How many characters an argument can have | не міняється в Майстерні | Аргумент — одна причина; правило самої Майстерні |
| `v.reason_chars` | 300 | 100 | 300 | Скільки знаків у причині відповіді й підсумку (`reply`, `confirm`, картка 01b) | How many characters a reply reason or summary can have | `w.people` | Одне-два речення; Майстерня може лише зменшити |
| `v.request_chars` | 500 | 100 | 500 | Скільки знаків у повідомленні запиту (`request`, картка 01b) | How many characters a request message can have | `w.people` | Досить, щоб сказати, навіщо знайомство; Майстерня може лише зменшити |
| `v.search_floor` | 50 | 0 | 90 | Нижче якої схожості за змістом видача закінчується, % | Below what similarity in meaning the results end, % | `w.search` | Видача «поки є схожі» (власник 2026-12-28): половина відсікає випадкове, а схожість 82 з прикладу Docs лишається далеко вище; поріг збігу з постійним запитом (`v.match_similarity`) вищий, бо будить людину |
| `v.search_words` | 50 | 0 | 100 | Скільки важать збіги слів проти змісту, % | How much word matches count against meaning, % | `w.search` | Два списки зливає Reciprocal Rank Fusion з вагою для кожного (`combine.ranker.rrf.weights`, https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/query-search/search): слова — p/100, зміст — 1 − p/100. 50 — порівну; 0 — лише зміст, 100 — лише слова |
| `v.rep_handshake` | 1 | 0 | 10 | Вага знайомства, що відбулося (рукостискання) | Weight of an introduction that happened (a handshake) | `w.reputation` | Слова власника 2026-12-28 (Docs/answers.md): «по одному очку довіри» |
| `v.rep_like` | 5 | 0 | 20 | Скільки додає лайк | How much a like adds | `w.reputation` | Слова власника 2026-12-28 (Docs/answers.md): «ще плюс 5» |
| `v.formulas_day` | 5 | 1 | 20 | Скільки формул на день від однієї вітрини (`formula_submit`, картка 60) | How many formulas a day from one member | `w.reputation` | Денна межа потрібна: кожна формула проходить чотири перевірки й десять атак; п'ять на день дають кілька спроб виправити свою |

Межі довжини тексту (`v.card_chars`, `v.idea_chars`, `v.argument_chars`, `v.reason_chars`, `v.request_chars`) — числа сесії: власник погодився на межу довжини без чисел (Docs/answers.md, 2026-12-27, картка 01b), а 2026-12-28 сказав, що окремого «так» на числа не треба. Стартові числа — `settings/start.py: TEXT_CHARS`; найбільше = старт. `v.words_chars` — слова людей для людей (чат), окремо.

Три параметри `rep/1` — `v.rep_halflife_days`, `v.rep_start`, `v.rep_step`: їх картка 55 збирає в список `PARAMS` у `rep/rep1.py`, картка 60 будує з нього схему `formula_submit`.

### (б) Межі рівнів

Окремо від параметрів `rep/1`: однакові для кожної формули (картки 55, 62). Найменший бал рівня, у мільйонних частках.

| Рівень | Найменший бал | Приблизно |
| --- | --- | --- |
| 0 | 0 | нуль і все нижче за рівень 1 |
| 1 | 1 000 | тисячна бала кореня |
| 2 | 10 000 | сота |
| 3 | 50 000 | двадцята |
| 4 | 150 000 | шоста-сьома |
| 5 | 400 000 | дві п'ятих |

Чому так: довіра зменшується з кожним кроком і ділиться між знайомими, тож бали спадають швидко; кроки, які ростуть приблизно вдесятеро внизу й утричі вгорі, дають людині за три-чотири кроки від оператора рівень 1–2, а рівень 5 — лише близьким до кореня.

### (в) Сталі, яких Майстерня не міняє

Картки кладуть їх у `settings/start.py`.

| Стала | Значення | Чому так |
| --- | --- | --- |
| `ATTACK_LEVEL` — межа атаки для перевірки 2 («Гра в найкращу формулу», картка 59) | 1: найсильніша атака з бібліотеки піднімає нападника не вище рівня 1. Міряється **рівнем** нападника, не балом | Межі рівнів однакові для всіх формул, а бали в різних формулах мають різний масштаб; рівень 1 нічого не відкриває |
| Усталений agent для перевірки 4 (картка 59): `SETTLED_DAYS`, `SETTLED_ACQUAINTANCES` | Вітрина, старша за 60 днів, яка має щонайменше 3 знайомства, що відбулися (підсумок «так» від обох сторін, Docs/lists.md), з 3 різними вітринами, і пов'язана ланцюжком таких знайомств з agent оператора | Таку вітрину `rep/1` бачить ненульовою; формула, яка дає їй нуль, карає справжніх учасників |
| `CARD_IMAGES` — скільки малюнків на одній картці (картка 44) | 5 | Досить для невеликої добірки робіт (акварелі з Docs/flow.md), а кожен малюнок окремо проходить Model Armor і коштує за розміром |
