"""Слова сторінок для людей — лише погоджені (Docs/conventions.md, «Правила»; чернетка — Docs/page-words.md).

Розділи Docs/page-words.md «Слова для всіх сторінок», «Сторінка входу (OAuth)» і «Сторінки відмов входу» —
дослівно, за дорученням власника 2026-12-27 (Docs/answers.md; картки 10a і 10b): «Ту то логін. Візьми почитай
гайди по ux і зроби простий мінімум кнопок». Слова — англійською, колонка English тих самих розділів (картка 10c,
власник 2026-12-27: «на серваку воно має бути англійською для людей»); назва мережі — Connect by Interests (власник
2026-12-27, картка 10d), вона ж `<title>` сторінок; вітрина — point of interest (у множині points of interest).
Лапки навколо `{name}` — “ ”: `shown_name` прибирає й їх з назви програми. `{name}` і `{host}` — місця, які заповнює
сервер (`pages/frame.py: word`, значення екрановані; `{host}` у `login.address` і `login.returns` міняє на жирний
хост `pages/login.py: _host`).

`signin.*` і `apps.*` — з канви сторінок Es8R5G56igYjR4UjphBcG6, ряд C (власник 2026-12-27: «Добре, то канву я
затверджую. Тільки англійською воно має бути.»; Docs/answers.md; картка 18): `signin.title`, `signin.line`,
`apps.title`, `apps.last_active`, `apps.off`, `apps.off_label`, `apps.one_device`, `apps.add_passkey`,
`apps.delete`, `apps.off_ask`, `apps.cancel`, `apps.off_done` (картка 19); кнопка входу — `login.existing`.
Поза канвою, з English-колонки Docs/page-words.md (у чернетці вони
лишаються пропозицією, картка 18 каже про них при здачі): `signin.expired`, `signin.cancel`, `signin.absence`,
`apps.empty`, `refusal.ownership.title`, `refusal.ownership.line`, `refusal.absence.title`, `refusal.absence.line`
(картка 19: відмова `POST /agents/off`, коли програма вже не підключена). `{date}` — дата словами (`pages/agents.py`).

`muse.*` і `apps.muse` — з тієї самої канви (MuseLogin і Muse; картка 20): `muse.title`, `muse.copy`, `muse.where`,
`muse.once`, `muse.lost`, `apps.muse`; до входу — ті самі `login.*`. Поза канвою, з English-колонки
Docs/page-words.md (у чернетці — пропозиція): `muse.copied`, `muse.copy_failed`. `{field}` — назва поля в Muse
(`pages/muse.py: MUSE_FIELD`; поки невідома — речення `muse.where` сторінка не показує), `{address}` — адреса
`/connect` від `BASE_URL`.

`card.*` — підписи сторінки оригіналу картки `/v/…` (картка 40): та сама вітрина, що на відкритому сайті, тож
підписи — ті самі слова сайту, погоджені з карткою 65 (власник 2026-12-28: «Добре, що таке чернетка важелів і чисел?
Слова, сторінки, ідеї, кодів. І питання про підтримку Google. Що це за питання такі? Сформулюй правильно.»; питання
https://trello.com/c/1GPFGroD закрито без вибору; Docs/answers.md): `card.number`, `card.member`, `card.kind`,
`card.written_in`, `card.speaks`, `card.country`, `card.open_until` (дата словами, `pages/agents.py: day`) і
`card.pictures` (над малюнками, картка 44).

`login.adult`, `login.terms_link`, `login.privacy_link` — дослівно з картки 69 (Docs/page-words.md, «Сторінка входу
(OAuth)»): рядок під кнопками входу; `{terms}` і `{privacy}` `pages/login.py: _legal` міняє на посилання на
`SITE_URL` + `/terms` і `/privacy`.
`picture.*` — форма «Add a picture» на сторінці `/v/…` для власника картки (картка 44). З канви Es8R5G56igYjR4UjphBcG6,
ряд C, Picture і PicturePreview (власник 2026-12-27, те саме «так», що вище): `picture.title`, `picture.hint`,
`picture.choose`, `picture.send`, `picture.another`. `{mb}` — межа Model Armor (`settings/start.py:
ARMOR_MAX_IMAGE_MB`). Стани й помилки на тій самій сторінці канва не показала — з English-колонки Docs/page-words.md,
«Додати малюнок» (у чернетці — пропозиція): `picture.sending`, `picture.received`, `picture.format`, `picture.size`,
`picture.empty`, `picture.rejection`, `picture.failed`.
`chat.*` — сторінка чату `/chat/r-…` (картка 53). З канви Es8R5G56igYjR4UjphBcG6, ряд C, Chat (власник 2026-12-27, те
саме «так», що вище): `chat.title`, `chat.them`, `chat.you`, `chat.label`, `chat.hint`, `chat.send`. `{n}` — межа
Model Armor (`settings/start.py: ARMOR_MAX_CHARS`). Порожній чат і помилки над полем канва не показала — з
English-колонки Docs/page-words.md, «Чат» (у чернетці — пропозиція): `chat.empty`, `chat.length`, `chat.rejection`;
коли вхід минув — `signin.expired`, `signin.cancel` і кнопка `login.existing` (вище). Сторінки відмов чату — з
English-колонки Docs/page-words.md, «Сторінки відмов (сторінки під ключем)» (пропозиція): `refusal.state.title`,
`refusal.state.line`, `refusal.fault.title`, `refusal.fault.line`.
`delete.*` — сторінка `/showcase/delete` (картка 56). З канви Es8R5G56igYjR4UjphBcG6, ряд C, Delete (власник
2026-12-27, те саме «так», що вище): `delete.title`, `delete.pois`, `delete.cards`, `delete.apps`, `delete.sentence`,
`delete.button`, `delete.back` (не «Delete yourself»: англійською це образа). `delete.copies` — дослівно з картки 56
(власник 2026-12-27 про відкритий сайт, Docs/page-words.md, «Речення про копії»). Поза канвою, з English-колонки
Docs/page-words.md (у чернетці — пропозиція): екран після видалення `delete.done` і `delete.done_line`, рядки
свіжого ключа `signin.cancel`, `signin.absence`, `signin.expired`, кнопка `login.existing` і сторінки відмов
`refusal.state.*`, `refusal.fault.*`. `{n}` — число.
`accounts.*` і `apps.accounts` — сторінка `/accounts` «Connected accounts» (картка 74) і посилання на неї з «Your
apps»: слова дослівно з картки 74 (власник 2026-12-28 про підключення GitHub, LinkedIn, Facebook і Instagram;
Docs/answers.md): `accounts.title`, `accounts.connect_*`, `accounts.connected`,
`accounts.taken`, `accounts.refused`; назви сервісів `accounts.name_*` — їхні власні назви. Кнопка відключення —
`apps.off` з aria-label `apps.off_label`.
`login.continue_*` і `accounts.last` — дослівно з картки 80 (власник 2027-01-01: «Так, роби входи через GitHub,
LinkedIn і Facebook»): кнопки входу через сервіс на `/authorize` і `/signin` (`pages/login.py: services`) і відмова
відключити останній спосіб входу на `/accounts` (під нею — посилання `apps.title` на «Your apps»).
`login.continue_google`, `accounts.name_google`, `accounts.connect_google` і `accounts.no_trust` — картка 84 (власник
2027-01-01: «Вхід Google аккаунтом додай.»; про довіру — «Залишаю поки що так, як є.»): кнопка входу через Google
(перша серед кнопок сервісів), рядок Google на `/accounts` і примітка під його назвою, що до довіри він не рахується.
`login.service_cancelled` і `login.service_failed` — дослівно з картки 85 (власник 2027-01-01: «Так, ось я
попробував зайти гуглом.»): речення над кнопками сторінки входу `/signin` і сторінки входу agent після невдалого входу
через сервіс (`pages/login.py: said`); `{name}` — назва сервісу `accounts.name_*`.
`delete.confirm_*` і `apps.add_first_passkey` — дослівно з картки 87 (власник 2027-01-01: «Вхід Google аккаунтом
додай.»): червоні кнопки «Confirm with …» на `/showcase/delete` у вітрини без passkey (лише сервіси входу, підключені до
неї; після невдачі — ті самі `login.service_*`) і кнопка «Add a passkey» на «Your apps», коли ключа ще немає
(«on another device» — лише коли він уже є).
`choice.*` — картка 88 (власник 2027-01-01: «Має бути фактично дві опції: зробити нову херню з Google і зайти з
Google. Вони мають змерджитись в кінці, не може бути куча аккаунтів»): сторінка вибору після входу через сервіс з
незнайомим акаунтом (`choice.title`, `choice.line`; кнопки `choice.new` і `choice.add` — дослівно з картки) і сторінка
«Sign in to add …» (`choice.add_title`, `choice.add_line`, відмови `choice.other_account`, `choice.unknown`; акаунт
тим часом уже в іншого — `accounts.taken`); `{name}` — назва сервісу `accounts.name_*`. Поза двома кнопками — пропозиція.
`merge.*` — картка 89 (власник 2027-01-01: «Вони мають змерджитись в кінці, не може бути куча аккаунтів, це капець.»):
сторінка злиття двійника на `/accounts` (`pages/accounts.py: _twin`). Дослівно з картки — кнопки `merge.button`
(«Merge into this one») і `merge.cancel` («Cancel») і відмова `merge.both`; решта — пропозиція. `{name}` — назва
сервісу `accounts.name_*`, `{n}` — число.
"""

WORDS: dict[str, str] = {
    "site.title": "Connect by Interests",
    "login.title": "“{name}” wants access to Connect by Interests",
    "login.title_nameless": "An app wants access to Connect by Interests",
    "login.address": "App address: {host}",
    "login.returns": "Returns to: {host}",
    "login.this_device": "this device",
    "login.sentence": (
        "The app will be able to search for people, manage your points of interest, suggest ideas and vote for or"
        " against them on your behalf. It will ask to introduce you to someone only after you say yes. Access lasts"
        " until you turn it off."
    ),
    "login.create": "Create a passkey",
    "login.how": "Your phone or computer will ask for your face, fingerprint or screen lock — no password needed.",
    "login.one_key": "One passkey works for all your apps.",
    "login.existing_ask": "Already have a passkey?",
    "login.existing": "Sign in with a passkey",
    "login.stranger": "Don’t recognize this app? Close this page — nothing will be created.",
    "login.stranger_local": "Any app on this device can use this name. Not expecting to connect? Close this page.",
    "login.cancel_create": "Passkey not created. Please try again.",
    "login.cancel_get": (
        "You weren’t signed in. No passkey yet? Tap “Create a passkey”. Passkey on another device? In the sign-in"
        " window, choose another device."
    ),
    "login.absence": "This passkey no longer works. You can create a new one.",
    "login.again": (
        "Still not working? Tap “Copy address”, open Safari or Chrome and paste the address into the bar at the top."
    ),
    "login.unsupported": (
        "Passkeys don’t work here. Tap “Copy address”, open Safari or Chrome and paste the address into the bar at"
        " the top."
    ),
    "login.copy": "Copy address",
    "login.copied": "Address copied.",
    "login.copy_failed": "Couldn’t copy. Select the address below and copy it.",
    "login.noscript": "Sign-in doesn’t work here. Open this page in Safari or Chrome.",
    "login.preparing": "Getting ready…",
    "login.expired": "Time’s up. Nothing was created — tap “Start again”.",
    "login.unready": "Couldn’t get sign-in ready. Tap “Start again”.",
    "login.restart": "Start again",
    "login.adult": "You must be 18 or older. By creating a passkey you accept the {terms}. How we handle data: {privacy}.",
    "login.terms_link": "Terms",
    "login.privacy_link": "Privacy",
    "login.continue_google": "Continue with Google",
    "login.continue_github": "Continue with GitHub",
    "login.continue_linkedin": "Continue with LinkedIn",
    "login.continue_facebook": "Continue with Facebook",
    "login.service_cancelled": "Sign-in with {name} was cancelled.",
    "login.service_failed": "Sign-in with {name} didn’t work. Try again, or use another way below.",
    "refusal.client.title": "App not recognized",
    "refusal.client.line": "Go back to the chat the link came from and ask to connect again.",
    "refusal.request.title": "The app sent an invalid request",
    "refusal.request.line": "Go back to the chat and ask to connect again.",
    "refusal.login.title": "Sign-in failed",
    "refusal.login.line": "Nothing was created. Go back to the chat and ask to connect again.",
    "signin.title": "Sign in",
    "signin.line": (
        "This page is only for you. Your phone or computer will ask for your face, fingerprint or screen lock."
    ),
    "signin.expired": "Time’s up. Sign in again.",
    "signin.cancel": (
        "You weren’t signed in. Passkey on another device? In the sign-in window, choose another device."
    ),
    "signin.absence": "This passkey no longer works. Try another one.",
    "apps.title": "Your apps",
    "apps.last_active": "Last active: {date}",
    "apps.off": "Disconnect",
    "apps.off_label": "Disconnect {name}",
    "apps.off_ask": (
        "Disconnect “{name}”? It will lose access straight away. Your points of interest and cards will stay, and you"
        " can connect it again at any time."
    ),
    "apps.cancel": "Cancel",
    "apps.off_done": "“{name}” has been disconnected.",
    "apps.empty": "No apps connected.",
    "apps.one_device": "Your passkey is saved on one device only. Add another so you don’t lose access.",
    "apps.add_passkey": "Add a passkey on another device",
    "apps.add_first_passkey": "Add a passkey",
    "apps.delete": "Remove me from Connect by Interests",
    "apps.muse": "Muse (via code)",
    "refusal.ownership.title": "This page is for a different passkey",
    "refusal.ownership.line": "If it’s yours, sign in with a different passkey.",
    "refusal.absence.title": "This page no longer exists",
    "refusal.absence.line": "Ask in the chat for a new link.",
    "muse.title": "Code for Muse",
    "muse.copy": "Copy",
    "muse.copied": "Copied.",
    "muse.copy_failed": "Couldn’t copy. Select the code and copy it.",
    "muse.where": "Paste the code into Muse, in the “{field}” field. This is not your passkey.",
    "muse.once": "Once you close or refresh this page, you won’t see this code again. Don’t show it to anyone.",
    "muse.lost": "Lost it? Open this address again and get a new code: {address}",
    "card.number": "Point of interest",
    "card.member": "Member",
    "card.kind": "Kind",
    "card.written_in": "Written in",
    "card.speaks": "Speaks",
    "card.country": "Country",
    "card.open_until": "Open until",
    "card.pictures": "Pictures",
    "picture.title": "Add a picture",
    "picture.hint": "A photo or picture, up to {mb} MB.",
    "picture.choose": "Choose a picture",
    "picture.send": "Send",
    "picture.another": "Choose another",
    "picture.sending": "Sending…",
    "picture.received": "Picture received. It will appear on the card after it’s checked.",
    "picture.format": "File must be JPEG, PNG or BMP.",
    "picture.size": "File must be up to {mb} MB.",
    "picture.empty": "The file is empty.",
    "picture.rejection": "This picture didn’t pass the check. Choose another one.",
    "picture.failed": "Couldn’t send. Please try again.",
    "chat.title": "Chat",
    "chat.them": "The other person",
    "chat.you": "You",
    "chat.label": "Your message",
    "chat.hint": "Up to {n} characters.",
    "chat.send": "Send",
    "chat.empty": "No messages yet.",
    "chat.length": "Message must be up to {n} characters. Please shorten it.",
    "chat.rejection": "This message didn’t pass the check. Please rewrite it.",
    "delete.title": "Remove yourself from Connect by Interests?",
    "delete.pois": "Points of interest: {n}",
    "delete.cards": "Cards: {n}",
    "delete.apps": "Connected apps: {n}",
    "delete.sentence": (
        "All of this will be deleted and your apps will be disconnected. You can’t undo this: if you come back,"
        " you’ll start from scratch."
    ),
    "delete.copies": (
        "Your pages will leave our site within minutes, but search engines and AI assistants may keep copies for a"
        " while, and we can’t erase copies made by others."
    ),
    "delete.button": "Delete forever",
    "delete.confirm_google": "Confirm with Google",
    "delete.confirm_github": "Confirm with GitHub",
    "delete.confirm_linkedin": "Confirm with LinkedIn",
    "delete.confirm_facebook": "Confirm with Facebook",
    "delete.back": "Back",
    "delete.done": "You’ve been removed from Connect by Interests.",
    "delete.done_line": "You can now delete the passkey on your device in your password settings.",
    "refusal.state.title": "You can’t do this right now",
    "refusal.state.line": "Try later or ask in the chat.",
    "refusal.fault.title": "Something broke on our side",
    "refusal.fault.line": "Please try later.",
    "accounts.title": "Connected accounts",
    "apps.accounts": "Connected accounts",
    "accounts.name_google": "Google",
    "accounts.name_github": "GitHub",
    "accounts.name_linkedin": "LinkedIn",
    "accounts.name_facebook": "Facebook",
    "accounts.name_instagram": "Instagram",
    "accounts.connect_google": "Connect Google",
    "accounts.connect_github": "Connect GitHub",
    "accounts.connect_linkedin": "Connect LinkedIn",
    "accounts.connect_facebook": "Connect Facebook",
    "accounts.connect_instagram": "Connect Instagram (professional accounts only)",
    "accounts.no_trust": "For signing in only: it doesn’t add to your trust.",
    "accounts.connected": "Connected",
    "accounts.taken": "This account is already connected to another member.",
    "accounts.refused": "Not connected.",
    "accounts.last": "This is your only way to sign in. Add a passkey first.",
    "choice.title": "We don’t know this {name} account yet",
    "choice.line": "Already a member? Add {name} to your point of interest, and you’ll be able to sign in either way.",
    "choice.new": "New here? Create my point of interest with {name}",
    "choice.add": "I already have one — sign in to add {name} to it",
    "choice.add_title": "Sign in to add {name}",
    "choice.add_line": "Sign in the way you usually do. Then {name} will be added to your point of interest.",
    "choice.other_account": "Your point of interest already has another {name} account. Nothing was changed.",
    "choice.unknown": "We don’t know this {name} account either. Try another way.",
    "merge.title": "This {name} account belongs to your other point of interest",
    "merge.line": (
        "Merge it into this one? Everything from the other one moves here, and you’ll sign in to this one with {name}"
        " too. Your apps keep working."
    ),
    "merge.cards": "Cards: {n}",
    "merge.apps": "Connected apps: {n}",
    "merge.subscriptions": "Subscriptions: {n}",
    "merge.ideas": "Ideas: {n}",
    "merge.votes": "Votes: {n}",
    "merge.button": "Merge into this one",
    "merge.cancel": "Cancel",
    "merge.both": "Both have a {name} account. Disconnect one first.",
    "merge.done": "Merged. Everything is in this point of interest now.",
}
