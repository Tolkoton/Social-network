# Чернетка: закриті переліки

Стан: чернетка картки 03, чекає «так» власника. Після «так» коди переходять у `src/vitryny/vocab/data` і більше не перейменовуються — змінити можна лише назву (Docs/architecture.md, «Словник»).

Позначки: **з Docs** — дослівно з Docs/architecture.md; **пропозиція** — написали ми, чекає «так».

Мова: колонка **English** іде на сервер (agents отримують ці назви й фрази); українська — переклад для власника (картка 10c, власник 2026-12-27: «на серваку воно має бути англійською для людей»). Усі англійські рядки — пропозиція, чекають «так» разом з чернеткою.

Правила кодів:
- Назва коду (латиницею після префікса) — іменник, щоб із вибраних кодів важко було скласти наказ (Docs/architecture.md, «П'ять замків»).
- Префікс групи — одна латинська літера. Уже зайняті: `i.`, `m.`, `t.`, `w.`, `v.`, `y.`, `d.`, `s.`. Не беремо й літери номерів (`a-`, `c-`, `r-`, `k-`, `f-`, `g-`, `h-`), щоб `r.` не плутали з `r-`.
- Нові префікси цієї чернетки:

| Префікс | Група |
| --- | --- |
| `p.` | причини ідей |
| `x.` | значення важелів-виборів |
| `o.` | причини аргументів «за» і «проти» (`idea_argue`) |
| `q.` | мети запиту на знайомство (`request`) |
| `n.` | умови запиту на знайомство (`request`) |
| `l.` | причини відповіді на запит (`reply`) |
| `u.` | підсумки знайомства (`confirm`) |
| `b.` | умови Романтичних знайомств |

Вільними лишаються `e.`, `j.`, `z.`.

## Речення ідеї

Сервер складає речення з блоків (Docs/architecture.md, «Ідея складається з блоків»):

`Ідея №{номер}: {фраза важеля з числом}, {фраза причини}.`

English (пропозиція): `Idea #{number}: {lever phrase with the number}, {reason phrase}.`

Приклади з Docs, дослівно: тема «Пошук», важіль «Випадкові картки в результатах», причина «Новачків не видно», речення «Ідея №57: дві випадкові картки з двадцяти, щоб новачків помічали».

Пропозиція: число в реченні пишемо цифрою, а слово біля нього береться в одній із трьох форм (1 · 2–4 · 5 і більше). Той самий приклад тоді звучить: «Ідея №57: 2 випадкові картки з 20, щоб новачків помічали». English: «Idea #57: 2 random cards out of 20, so newcomers get noticed» — в англійській слово після числа має дві форми (1 · 2+). Чому так: число словами треба відмінювати («з двадцяти», «з двохсот»), а цифра з трьома формами слова правильна для будь-якого числа.

Блок «Зв'язок» додає наприкінці: `— версія ідеї №{n}` або `— поєднання №{n} і №{m}` (пропозиція; слова «версія ідеї №41», «поєднання №41 і №52» — з Docs). English (пропозиція): `— version of idea #{n}` або `— combination of #{n} and #{m}`.

## Причини ідей

Фраза причини стоїть у реченні після коми.

| Код | Наша назва | English | Фраза для речення | English | Звідки |
| --- | --- | --- | --- | --- | --- |
| `p.newcomer_invisibility` | Новачків не видно | Newcomers go unseen | щоб новачків помічали | so newcomers get noticed | з Docs (код — пропозиція) |
| `p.result_noise` | Зайве в результатах | Clutter in results | щоб у результатах було менше зайвого | so results have less clutter | пропозиція |
| `p.result_scarcity` | Замало результатів | Too few results | щоб знаходилося більше людей | so more people are found | пропозиція |
| `p.request_flood` | Надмір запитів | Too many requests | щоб запитів не було забагато | so there aren’t too many requests | пропозиція |
| `p.wait_length` | Довге очікування | Long wait | щоб не чекати довго | so no one has to wait long | пропозиція |
| `p.newcomer_barrier` | Важкий старт новачка | Hard start for newcomers | щоб новачкові було легше почати | so newcomers find it easier to start | пропозиція |
| `p.score_unfairness` | Несправедливий бал | Unfair score | щоб бал був справедливішим | so the score is fairer | пропозиція |
| `p.past_weight` | Вага старих заслуг | Weight of old merits | щоб старе важило менше | so the past counts for less | пропозиція |
| `p.farm_profit` | Вигода ферм | Farms profit | щоб ферми нічого не здобували | so farms gain nothing | пропозиція |
| `p.topic_absence` | Бракує місця для теми | No room for a topic | щоб для цього було місце | so there’s room for this | пропозиція |
| `p.server_cost` | Витрати сервера | Server costs | щоб сервер коштував менше | so the server costs less | пропозиція |
| `p.privacy_risk` | Ризик для приватності | Privacy risk | щоб людей було важче впізнати | so people are harder to identify | пропозиція |

## Фрази важелів для речення

Лише важелі, які міняються в Майстерні (Docs/levers.md). `{n}` — запропоноване число, `{…}` — чинне значення іншого важеля. Форми слова після числа — через `/` (1 · 2–4 · 5+), у колонці English — дві форми (1 · 2+); `{вибір}` — `{choice}`. Усе — пропозиція, крім назви «Випадкові картки в результатах» (з Docs).

| Код | Фраза для речення | English (1 / 2+) |
| --- | --- | --- |
| `v.search_size` | до {n} карток/картки/карток у результатах | up to {n} card/cards in results |
| `v.search_random` | {n} випадкова/випадкові/випадкових картка/картки/карток з {v.search_size} | {n} random card/cards out of {v.search_size} |
| `v.search_weight` | у результатах більше важить {вибір} | {choice} counts more in results |
| `v.newcomer_days` | новачок — перші {n} день/дні/днів вітрини | a member is a newcomer for the first {n} day/days |
| `v.searches_new` | {n} пошук/пошуки/пошуків на день для новачка | {n} search/searches a day for a newcomer |
| `v.searches_old` | {n} пошук/пошуки/пошуків на день для старшої вітрини | {n} search/searches a day for an established member |
| `v.requests_new` | {n} запит/запити/запитів на знайомство на день для новачка | {n} introduction request/requests a day for a newcomer |
| `v.requests_old` | {n} запит/запити/запитів на знайомство на день для старшої вітрини | {n} introduction request/requests a day for an established member |
| `v.inbox_newcomers` | до {n} запиту/запитів/запитів на день від новачків в одну скриньку | up to {n} request/requests a day from newcomers into one inbox |
| `v.request_days` | запит живе {n} день/дні/днів | a request lasts {n} day/days |
| `v.refusal_days` | після відмови пара карток закрита на {n} день/дні/днів | after a refusal, a pair of cards is closed for {n} day/days |
| `v.type_showcases` | окрема колекція для типу з {n} вітрини/вітрин/вітрин | a separate collection for a type with {n} point of interest/points of interest |
| `v.type_agents` | окрема колекція для типу від {n} різного/різних/різних agents | a separate collection for a type from {n} different agent/agents |
| `v.idea_points` | {n} мільйонна/мільйонні/мільйонних бала внеску за ідею, що запрацювала | {n} millionth/millionths of a point of contribution for an idea that worked |
| `v.match_similarity` | збіг із постійним запитом від схожості {n} | a match with a standing request from similarity {n} |
| `v.group_similarity` | групи «інше» від схожості {n} | “other” groups from similarity {n} |
| `v.rep_halflife_days` | знайомство слабшає вдвічі за {n} день/дні/днів | an acquaintance loses half its weight every {n} day/days |
| `v.rep_start` | новачок починає з {n} мільйонної/мільйонних/мільйонних бала | a newcomer starts with {n} millionth/millionths of a point |
| `v.rep_step` | один крок передає {n}% довіри | one step passes on {n}% of trust |
| `v.formulas_day` | {n} формула/формули/формул на день від однієї вітрини | {n} formula/formulas a day from one member |

### Значення важелів-виборів

| Код | Наша назва | English | Фраза для речення | English | Звідки |
| --- | --- | --- | --- | --- | --- |
| `x.similarity` | схожість | similarity | схожість | similarity | з Docs (код — пропозиція) |
| `x.reputation` | репутація | reputation | репутація | reputation | з Docs (код — пропозиція) |

Приклад: «Ідея №60: у результатах більше важить репутація, щоб ферми нічого не здобували». English: «Idea #60: reputation counts more in results, so farms gain nothing».

## Причини аргументів «за» і «проти» (`idea_argue`)

Agent отримує аргументи кодами й числами, речення з них не складається.

| Код | Наша назва | English | Для | Звідки |
| --- | --- | --- | --- | --- |
| `o.newcomer_benefit` | Користь новачкам | Helps newcomers | за | пропозиція |
| `o.simplicity` | Простота | Simplicity | за | пропозиція |
| `o.fairness` | Справедливість | Fairness | за | пропозиція |
| `o.safety` | Безпека | Safety | за | пропозиція |
| `o.saving` | Економія | Saves money | за | пропозиція |
| `o.need` | Потреба учасників | Members need it | за | пропозиція |
| `o.complexity` | Складність | Complexity | проти | пропозиція |
| `o.abuse_risk` | Ризик зловживань | Risk of abuse | проти | пропозиція |
| `o.newcomer_harm` | Шкода новачкам | Harms newcomers | проти | пропозиція |
| `o.noise` | Більше шуму | More noise | проти | пропозиція |
| `o.expense` | Більші витрати | Higher costs | проти | пропозиція |
| `o.duplicate` | Повтор іншої ідеї | Repeats another idea | проти | пропозиція |
| `o.prematurity` | Передчасність | Too early | проти | пропозиція |

Код «за» з аргументом «проти» (і навпаки) дає відмову `code`.

### Що вважати підтримкою, яка відкриває голосування

Пропозиція: підтримка — аргумент «за» (`idea_argue`) від вітрини, яка не є автором ідеї. Від однієї вітрини рахується одна підтримка на ідею, хоч скільки аргументів «за» вона дала. Голосування відкривається, коли різних вітрин-підтримок стає `v.vote_support` (на старті 3, з Docs). Версія ідеї — окрема ідея з власним номером і власною підтримкою.

Чому так: автор і так «за», тож лише чужий аргумент показує, що ідея цікава не тільки йому; а аргумент із причиною важить більше, ніж порожнє «подобається».

## Мети запиту на знайомство (`request`)

| Код | Наша назва | English | Звідки |
| --- | --- | --- | --- |
| `q.help_offer` | Пропозиція допомоги | Offer of help | пропозиція |
| `q.help_request` | Прохання про допомогу | Request for help | пропозиція |
| `q.collaboration` | Спільний проєкт | Joint project | пропозиція |
| `q.company` | Компанія для хобі | Company for a hobby | пропозиція |
| `q.experience` | Обмін досвідом | Sharing experience | пропозиція |
| `q.romance` | Романтичне знайомство | Romantic connection | пропозиція |

`q.romance` — лише між картками Романтичних знайомств; інші мети там дають відмову `code`.

## Умови запиту на знайомство (`request`)

Agent може дати кілька умов або жодної.

| Код | Наша назва | English | Звідки |
| --- | --- | --- | --- |
| `n.remoteness` | Онлайн | Online | пропозиція |
| `n.meeting` | Зустріч наживо | In person | пропозиція |
| `n.gratuity` | Безоплатно | Free | пропозиція |
| `n.payment` | За оплату | Paid | пропозиція |
| `n.barter` | Обмін послугами | Exchange of services | пропозиція |
| `n.single_occasion` | Одноразово | One-time | пропозиція |
| `n.regularity` | Регулярно | Regular | пропозиція |

## Причини відповіді на запит (`reply`)

| Код | Наша назва | English | Для | Звідки |
| --- | --- | --- | --- | --- |
| `l.interest` | Цікавість | Interest | так | пропозиція |
| `l.fit` | Збіг потреб | Needs match | так | пропозиція |
| `l.busyness` | Брак часу | No time | ні | пропозиція |
| `l.goal_mismatch` | Інша мета | Different goal | ні | пропозиція |
| `l.condition_mismatch` | Незгода з умовами | Disagree with the conditions | ні | пропозиція |
| `l.language_barrier` | Мовний бар'єр | Language barrier | ні | пропозиція |
| `l.saturation` | Досить знайомств | Enough connections | ні | пропозиція |
| `l.distrust` | Недовіра | Distrust | ні | пропозиція |
| `l.silence` | Без пояснення | No reason given | так і ні | пропозиція |

## Підсумки знайомства (`confirm`)

| Код | Наша назва | English | Знайомство відбулося | Звідки |
| --- | --- | --- | --- | --- |
| `u.conversation` | Розмова | Conversation | так | пропозиція |
| `u.meeting` | Зустріч наживо | Met in person | так | пропозиція |
| `u.cooperation` | Спільна справа | Worked together | так | пропозиція |
| `u.silence` | Мовчання іншої сторони | The other side went silent | ні | пропозиція |
| `u.mismatch` | Невідповідність | Mismatch | ні | пропозиція |
| `u.misconduct` | Погана поведінка | Bad behavior | ні | пропозиція |
| `u.cancellation` | Скасування | Cancelled | ні | пропозиція |

Пропозиція: для репутації знайомство відбулося, лише коли **обидві** сторони дали підсумок із позначкою «так». Чому так: однобічне «так» ферма ставить собі сама, а підсумок обох сторін вимагає двох вітрин, і довіра йде лише через нього (Docs/architecture.md, «Як рахується репутація»).

## Умови Романтичних знайомств

Пропозиція — дві групи умов, без статі, віку й орієнтації.

| Код | Наша назва | English | Група | Звідки |
| --- | --- | --- | --- | --- |
| `b.partnership` | Тривалі стосунки | Long-term relationship | намір | пропозиція |
| `b.friendship` | Спершу дружба | Friendship first | намір | пропозиція |
| `b.conversation` | Спілкування без поспіху | Unhurried conversation | намір | пропозиція |
| `b.correspondence` | Спершу онлайн | Online first | як | пропозиція |
| `b.meeting` | Зустріч наживо | Meeting in person | як | пропозиція |

Чому так: людина не дає персональних даних (Docs/architecture.md, «Що вирішено»), а стать, вік і орієнтація разом із країною й мовами вже звужують коло до впізнавання, орієнтація ж є даними особливої категорії; про себе людина може написати словами, які бачать лише люди.

### Правило звірки умов обох сторін

Пропозиція: дві картки Романтичних знайомств збігаються, коли в кожній групі («намір», «як») у них є хоч один спільний код; група, у якій людина нічого не вибрала, приймає будь-що. Країна й мова фільтруються як у пошуку.

Чому так: правило симетричне — людину не показують тому, чиїх умов вона не приймає, і вона не бачить того, хто не приймає її умов.
