"""Типи подій журналу — закритий перелік; новий тип дописує картка, яка його пише."""

from enum import StrEnum


class EventType(StrEnum):
    OPS_MIGRATED = "ops.migrated"  # vn db migrate застосував міграцію; nums: migration
    CLIENT_REGISTERED = "client.registered"  # програма agent представилася чи видано код для Muse; refs: k-; codes: вид (dcr, cimd, key)
    SHOWCASE_CREATED = "showcase.created"  # людина створила вітрину passkey-ем; showcase: a-
    PASSKEY_ADDED = "passkey.added"  # до вітрини додано passkey (credential id у журнал не йде); showcase: a-
    TOKEN_ISSUED = "token.issued"  # код обміняно на access і refresh token; showcase: a-; refs: a-, k-
    TOKEN_REFRESHED = "token.refreshed"  # refresh token обміняно на нову пару, старий відкликано; showcase: a-; refs: a-, k-
    CLIENT_DISCONNECTED = "client.disconnected"  # людина вимкнула програму на «Your apps»; showcase: a-; refs: a-, k-
    # людина видалила себе з мережі свіжим passkey (сторінка `/showcase/delete`, картка 56): тексти стерто подіями
    # text.erased поруч, token відкликано, рядки passkey, chat_message і subscription стерто, картки — deleted
    # (крім removed), запити pending з нею — expired, підключені акаунти стерто подіями account.unlinked поруч (картка
    # 74), вітрина — deleted; showcase: a-; refs: a-; nums — скільки чого: texts (стерто текстів і малюнків), cards,
    # tokens, passkeys, messages, subscriptions, requests, accounts (з картки 74). Тексту немає
    SHOWCASE_DELETED = "showcase.deleted"
    # людина злила свого двійника (вітрину B, чий акаунт сервісу щойно довела свіжим входом) у вітрину сесії A
    # (сторінка `/accounts`, картка 89, `auth/merge.py`): усе B — акаунти, passkey, token, тексти, картки, підписки,
    # ідеї, аргументи, голоси, запити, чат і підтвердження — тепер A; подвійні підписки, аргументи й голоси лишились
    # лише A, запити між A і B (з їхнім чатом і підтвердженнями) стерто; B — merged. showcase: a- A; refs — порядок
    # сталий: a- B (з), a- A (у); nums — скільки чого перейшло: accounts, passkeys, tokens, texts, cards,
    # subscriptions, ideas, arguments, votes, requests, messages, confirmations; dropped — подвійних прибрано; removed —
    # запитів між A і B стерто
    SHOWCASE_MERGED = "showcase.merged"
    # vn local backdate token зсунув last_seen token програми vn (refs: a-, k-) чи vn local backdate showcase —
    # created_at вітрини (refs: a-; codes: backdate.showcase) чи vn local backdate card — created_at і expires_at
    # картки (refs: c-; codes: backdate.card, картка 47); nums: days
    OPS_BACKDATED = "ops.backdated"
    # vn позначив вітрину перевірочною (`probe`, картка 42: vn login new, vn login key, vn smoke, vn canary,
    # vn probe existing); showcase: a-; refs: a-
    OPS_PROBE = "ops.probe"
    VOCAB_LOADED = "vocab.loaded"  # vn vocab load записав нові й змінені коди словника; codes: вони; nums: version
    # слова людини пройшли Model Armor чи ні; showcase: a-; refs: h-; codes — порядок сталий: вид (text), призначення
    # (card, idea, argument, reason, request, words), мова (код langs; для words і подій до картки 01b — немає),
    # стан (accepted, rejected), фільтри
    TEXT_SCREENED = "text.screened"
    TEXT_ERASED = "text.erased"  # слова людини стерто з оригіналів; showcase: a-; refs: h-
    # історична (картки 23–72; важелів немає з картки 73, нових таких подій ніхто не пише): нова версія налаштування
    # (засів, оператор, ідея Майстерні); codes: важіль v.…, хто (by.seed, by.operator), для вибору — його код x.…;
    # nums: version, value (для числа), idea (коли є)
    SETTING_CHANGED = "setting.changed"
    # дії вітрини; showcase: a-; пише сама дія в своїй транзакції:
    # вітрина шукала (`search`, картка 42) — лише перша сторінка видачі; refs: k-, c- (пошук своєю карткою); codes:
    # вид, у якому шукала (вид картки чи `kind` запиту); nums: results (скільки карток у видачі). Слів запиту немає;
    # стану не несе
    SEARCH_MADE = "search.made"
    # вітрина надіслала запит на знайомство (`request`, картка 51); refs — порядок сталий: r-, c- відправника, c-
    # отримувача, a- отримувача, h- тексту; codes: мова тексту. Тексту в журналі немає
    REQUEST_SENT = "request.sent"
    # отримувач відповів на запит (`reply`, картка 52); showcase — отримувач; refs — порядок сталий: r-, a-
    # відправника, h- причини (коли є); codes: yes чи no. Тексту в журналі немає
    REQUEST_ANSWERED = "request.answered"
    # людина написала в чаті прийнятого запиту (сторінка `/chat/r-…`, картка 53); showcase — автор; refs — порядок
    # сталий: r-, h- слів (призначення words). Тексту в журналі немає
    CHAT_POSTED = "chat.posted"
    # сторона прийнятого запиту сказала, чи відбулося знайомство (`confirm`, картка 54); showcase — та, що
    # підтверджує; refs — порядок сталий: r-, h- підсумку (коли є); codes: yes чи no; nums: liked (0 чи 1). Тексту в
    # журналі немає
    REQUEST_CONFIRMED = "request.confirmed"
    # обидві сторони сказали yes (`confirm`, картка 54) — знайомство відбулося, з нього рахується репутація (картка
    # 55); showcase немає (подія обох); refs — порядок сталий: a- відправника, a- отримувача, r-
    ACQUAINTANCE_CONFIRMED = "acquaintance.confirmed"
    # сторона підтвердженого знайомства вподобала другу (`confirm` з like, картка 54; пишеться поруч з
    # acquaintance.confirmed); showcase немає; refs — порядок сталий: a- того, хто вподобав, a- кого, r-
    ACQUAINTANCE_LIKED = "acquaintance.liked"
    # вітрина додала ідею в Майстерню (`idea_add`, картка 28); refs: k-, h- тексту; codes: тема w.…, мова, а в ідеях
    # до картки 73 ще важіль v.… і код вибору x.…; nums: idea, value (лише до картки 73), version_of, combines_1,
    # combines_2 (коли є)
    IDEA_ADDED = "idea.added"
    # вітрина дала аргумент «за» чи «проти» ідеї (`idea_argue`, картка 29); refs: k-, h- тексту; codes: сторона
    # (for, against), мова; nums: idea
    IDEA_ARGUED = "idea.argued"
    # вітрина проголосувала за ідею чи проти (`vote`, картка 29); refs: k- (програма з token); codes: сторона (for,
    # against), хто (human, agent); nums: idea
    VOTE_CAST = "vote.cast"
    # рішення оператора (`vn ideas accept|decline`, картка 35): ідею прийнято чи відхилено; showcase немає (це не дія
    # вітрини); codes: тема w.…; nums: idea
    IDEA_ACCEPTED = "idea.accepted"
    IDEA_DECLINED = "idea.declined"
    # ідею `open` знято від імені вітрини, що її додала (`workshop/withdraw.py`, картка 76: так canary знімає свої
    # ідеї); showcase: a- автора; codes: тема w.…; nums: idea. `ideas` і сайт ідеї в стані `withdrawn` не показують
    IDEA_WITHDRAWN = "idea.withdrawn"
    # вітрина замінила підписки на теми Майстерні (`subscribe`, картка 26); showcase: a-; refs: k-; codes: новий набір тем
    # w.… за кодом (порожній — відписалася від усіх)
    SUBSCRIPTION_CHANGED = "subscription.changed"
    # вітрина опублікувала картку (`card_publish`, картка 39); refs: c-, k-, h- тексту; codes — порядок сталий: вид,
    # мова тексту, мови (стільки, скільки nums.langs), країна (коли є); nums: term, langs. Тексту в журналі немає
    CARD_PUBLISHED = "card.published"
    CARD_WITHDRAWN = "card.withdrawn"  # вітрина зняла свою картку (`card_withdraw`, картка 39); refs: c-
    # строк картки минув — нічна робота зняла її (`jobs/night.py`, картка 47); showcase — власник; refs: c-
    CARD_EXPIRED = "card.expired"
    # нічна робота пройшла (`jobs/night.py`, картка 47); showcase немає; nums: expired, left. Стану не несе
    NIGHT_RAN = "night.ran"
    # нічна робота порахувала довіру всім вітринам active (`rep/trust.py: write`, картка 55); showcase немає; nums:
    # showcases (скільки вітрин), nonzero (скільки з балом понад 0). Рядки trust, чий бал змінився, мають at цієї події
    TRUST_COMPUTED = "trust.computed"
    # пошук своєю карткою не знайшов нікого — картка стала постійним запитом (`search`, картка 43); refs: c-
    CARD_STANDING = "card.standing"
    # нова картка пасує до постійного запиту (`card_publish`, картка 43); showcase — власник постійного запиту; refs:
    # постійна картка, тоді нова; nums: similarity (0–100). Стану не несе
    MATCH_FOUND = "match.found"
    # оператор зняв картку (`vn cards remove`, картка 69): незаконна, проти Terms чи учасникові нема 18; showcase —
    # власник; refs: c-; codes: removal.illegal | removal.terms | removal.age. Текст стирає `text.erased` поруч
    CARD_REMOVED = "card.removed"
    # оператор стер текст ідеї чи аргументу Майстерні (`vn ideas remove`, картка 69); showcase — автор тексту; refs:
    # h-; codes: removal.illegal | removal.terms | removal.age; nums: idea. Стан несе `text.erased` поруч, ця — ні
    TEXT_REMOVED = "text.removed"
    # одноразова адреса для малюнка картки (`upload_link`, картка 44); refs: c-, k-. Стану не несе
    UPLOAD_ISSUED = "upload.issued"
    # PUT на адресу малюнка чи форма сторінки `/v/…` (картка 44); showcase — власник картки; refs: c-, k- (немає —
    # зі сторінки), h- (коли файл дійшов до Model Armor: рядок human_text kind image); codes — підсумок: accepted,
    # rejected, size, format, fault (збій Google, рядка немає) чи token (адреса вже використана, прострочена чи картка
    # вже не active)
    UPLOAD_USED = "upload.used"
    # людина підключила зовнішній акаунт на сторінці `/accounts` (картка 74); showcase: a-; codes — порядок сталий:
    # сервіс (google — з карткою 84, github, linkedin, facebook, instagram), key (HMAC-SHA256 hex від `сервіс:номер` секретом LINK_KEY).
    # Номера акаунта в сервісі, імені й token у журналі немає
    ACCOUNT_LINKED = "account.linked"
    # людина відключила акаунт на `/accounts` чи видалила себе (`showcase.deleted` поруч, картка 56); showcase: a-;
    # codes — ті самі: сервіс, key
    ACCOUNT_UNLINKED = "account.unlinked"
