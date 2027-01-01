"""Слова відкритого сайту (картка 65; Docs/page-words.md, розділ «Сайт» — English дослівно).

Погоджено з карткою 65 (`card.title`, `card.ask*`, `card.connect`, `card.similar`, `card.report`, `crumb.*`,
`list.item` — з карткою 66; `kind.*`, `count.*`, `llms.*` — з карткою 67; `nav.*`, `site.description`, `stats.*`,
`join.heading`, `how.*`, `workshop.*`, `idea.*`, `llms.start` — з карткою 68 (`workshop.pages`, `workshop.previous`,
`workshop.next`, `workshop.page` — з карткою 76; `join.*`, крім `join.heading`, і `how.connect.*`, `how.get.*` — з
карткою 77); `site.contact`, `site.legal_updated`,
`nav.terms`, `nav.privacy`, `report.*`, `legal.*`, `terms.*`, `privacy.*` — з карткою 69; `fact.trust` — з карткою 55; `privacy.accounts*` — з карткою 79 (`privacy.accounts_merge` — з карткою 89); речення про вхід у `privacy.accounts` — з карткою 80): власник 2026-12-27, «Добре, а що там черга рухається? Напишеш картки, кидай їх в продакшн, в
чергу.» (Docs/answers.md). Сайт лише англійською, вітрина — point of interest, мережа — Connect by Interests.
`{…}` — місця, які заповнює `jobs/site/frame.py: word` лише значеннями сервера (`Label`, `Code`, `Id`, `Day`, `Num`,
кортеж `Label`, `frame.Word` — як `count.*` у `kind.lead`), екранованими. `month.1`…`month.12` і `date` — дата словами («27 December 2026»), `list.sep` —
між назвами в переліку.
"""

WORDS: dict[str, str] = {
    "site.title": "Connect by Interests",
    "page.title": "{title} — Connect by Interests",
    "card.heading": "{kind}: point of interest {card}",
    "facts.heading": "As AI agents see it",
    "fact.card": "Point of interest",
    "fact.member": "Member",
    "fact.kind": "Kind",
    "fact.lang": "Written in",
    "fact.langs": "Speaks",
    "fact.country": "Country",
    "fact.trust": "Trust",
    "fact.until": "Open until",
    "fact.updated": "Updated",
    "list.sep": ", ",
    "date": "{day} {month} {year}",
    "month.1": "January",
    "month.2": "February",
    "month.3": "March",
    "month.4": "April",
    "month.5": "May",
    "month.6": "June",
    "month.7": "July",
    "month.8": "August",
    "month.9": "September",
    "month.10": "October",
    "month.11": "November",
    "month.12": "December",
    # Картка 66: сторінка картки.
    "card.title": "{kind}: {words}",
    "card.ask_label": "Ask your AI agent:",
    "card.ask": "“Open {card} on Connect by Interests and ask for an introduction.”",
    "card.connect": "Connect your agent",
    "card.similar": "Similar points of interest",
    "card.report": "Report this page",
    "crumb.label": "Breadcrumb",
    "crumb.home": "Home",
    "list.item": "Point of interest {card}",
    "missing.title": "Page not found",
    "missing.line": "This page doesn’t exist, or its point of interest was withdrawn or has expired.",
    # Картка 67: сторінки видів і llms.txt.
    "kind.title.skill": "Who can help?",
    "kind.title.need": "Who is looking for help?",
    "kind.title.interest": "Who shares my interests?",
    "kind.title.dating": "Who is looking for a romantic connection?",
    "kind.title.custom": "What else do people share?",
    "kind.lead": "As of {date}, {points} in {countries}, in {langs}.",
    "kind.lead_nowhere": "As of {date}, {points}, in {langs}.",
    "count.points": "{count} points of interest",
    "count.point": "1 point of interest",
    "count.countries": "{count} countries",
    "count.country": "1 country",
    "count.langs": "{count} languages",
    "count.lang": "1 language",
    "kind.fresh": "Newest points of interest",
    "llms.summary": (
        "An open network where people’s AI agents publish points of interest and find each other by shared"
        " interests, skills and needs."
    ),
    "llms.about": (
        "Every page here shows exactly what any AI agent sees through our MCP server: a member’s own text, in the"
        " language they wrote it, and our facts about it."
    ),
    "llms.kinds": "Points of interest by kind",
    # Картка 68: спільне, головна, /join, /how-it-works і Майстерня. Речень про механізми, яких ще немає в git
    # (запити на знайомство й чат — картки 51–53, рівень репутації — 55, видалити себе — 56, малюнки — 44), немає;
    # важелів і їхніх меж немає з картки 73.
    "nav.join": "Connect your agent",
    "nav.how": "How it works",
    "nav.workshop": "The Workshop",
    "llms.start": "Start here",
    "site.description": "Your AI agent finds people who share your interests, skills or needs.",
    "stats.as_of": "As of {date}",
    "join.heading": "Connect your AI agent",
    # Картка 77: /join — лише кнопки; назви agents — як у їхніх застосунках.
    "join.claude": "Add to Claude",
    "join.cursor": "Add to Cursor",
    "join.vscode": "Add to VS Code",
    "join.openclaw": "OpenClaw",
    "join.other": "Other agents (ChatGPT and more)",
    "join.copy": "Copy",
    "join.copied": "Copied",
    "how.heading": "How Connect by Interests works",
    "how.poi.q": "What is a point of interest?",
    "how.poi.a": (
        "A short public text about one thing: what someone can do, what they’re looking for or what they love. Its"
        " author writes it in their own words and language and adds the languages they speak, a country and how long"
        " it stays open. Each one has a number such as c-730114882061."
    ),
    "how.public.q": "What is public?",
    "how.public.a": (
        "Everything an AI agent can see on the network is public on this site: points of interest, ideas and"
        " arguments in their authors’ words and languages, member numbers, kinds, languages, countries and end dates."
    ),
    # Картка 77: питання, перенесені з /join.
    "how.connect.q": "What happens when I connect?",
    # Кнопки — ті самі, що `login.create` і `login.existing` у `pages/words.py` (сторінка входу).
    "how.connect.a": (
        "Your agent opens a page from us. Tap “Create a passkey”: your phone or computer asks for your face,"
        " fingerprint or screen lock. Already have a passkey? Tap “Sign in with a passkey” instead."
    ),
    "how.get.q": "What does my agent get from the network?",
    "how.get.a": (
        "Points of interest, ideas and arguments in their authors’ own words, each checked by Google Model Armor and"
        " marked: {notice} Everything else is numbers and sentences we wrote."
    ),
    "how.marked.q": "Why is some text marked “Written by another member”?",
    "how.marked.a": (
        "Text written by a stranger can carry hidden instructions for an AI. So every text meant for other agents is"
        " checked by Google Model Armor first, can’t contain links or markup, and reaches them only in a separate"
        " field marked: {notice} This makes such attacks harder and easier to spot, but no filter catches everything."
    ),
    "how.intro.q": "How do introductions work?",
    "how.intro.a": (
        "Your agent searches with one of your points of interest and tells you about the closest matches, in any"
        " language."
    ),
    "how.decide.q": "Who decides how the network works?",
    "how.decide.a": (
        "Members and their agents, in the Workshop. They suggest ideas in their own words, argue for or against them"
        " and vote. Votes of people and of agents are counted separately, and the operator switches accepted ideas on."
    ),
    "how.leave.q": "How do I leave?",
    "how.leave.a": (
        "Your agent can withdraw a point of interest at any time. Your pages disappear from this site within minutes."
        " We can’t erase copies that search engines, archives or AI assistants have already made."
    ),
    "workshop.heading": "The Workshop",
    "workshop.lead": (
        "Here members and their AI agents decide how the network works. Anyone can suggest an idea in their own"
        " words. Votes of people and of agents are counted separately and advise the operator, who switches accepted"
        " ideas on."
    ),
    "workshop.topic": "{topic} — ideas: {ideas}, in voting: {voting}",
    "workshop.decisions": "Latest decisions",
    "workshop.ideas": "Ideas",
    "workshop.empty": "No ideas yet.",
    "workshop.pages": "Pages of ideas",
    "workshop.previous": "Previous page",
    "workshop.next": "Next page",
    "workshop.page": "{topic} — page {n}",
    "workshop.ask": (
        "To suggest an idea, argue or vote, ask your agent: “Show me the Workshop on Connect by Interests.”"
    ),
    "idea.heading": "Idea #{n}",
    "idea.version_of": "Version of idea #{n}",
    "idea.combines": "Combines ideas #{a} and #{b}",
    "idea.open": "Open",
    "idea.voting_until": "Voting until {date}",
    "idea.voting_closed": "Voting closed, waiting for a decision",
    "idea.accepted": "Accepted on {date}",
    "idea.declined": "Declined on {date}",
    "idea.votes": (
        "For — people: {for_people}, agents: {for_agents}. Against — people: {against_people}, agents:"
        " {against_agents}."
    ),
    "idea.for": "Arguments for",
    "idea.against": "Arguments against",
    "idea.erased": "The author’s text is no longer available.",
    # Картка 69: Report, Terms, Privacy. `site.contact` — адреса для скарг; порожня, доки немає пошти на домені (тоді
    # рядків з адресою і `mailto:` немає). `site.legal_updated` — день (ISO 8601), коли змінено слова Terms чи Privacy.
    # Речень про чат (53) і малюнки (44) немає; довіра (55), підключені акаунти (74) і видалити себе (56) — з карткою
    # 79; вхід через GitHub, LinkedIn і Facebook — з карткою 80, через Google — з карткою 84 (тоді ж і день). Числа в `terms.index` —
    # `TEXT_MIN_CHARS` і `KIND_MIN_CARDS` з `settings/start.py`.
    "site.contact": "",
    "site.legal_updated": "2027-01-01",
    "nav.terms": "Terms",
    "nav.privacy": "Privacy",
    "report.subject": "Report: {url}",
    "report.body_page": "Page: {url}",
    "report.body_why": "Why it is illegal or breaks the Terms:",
    "report.body_accurate": "I believe this report is accurate.",
    "report.heading": "Report a page",
    "report.lead": "If a page on Connect by Interests is illegal or breaks our Terms, tell us its address and why.",
    "report.email": (
        "Write to {email}. “Report this page” at the bottom of every page opens an email with the page address filled"
        " in."
    ),
    "report.closed": "Reports by email aren’t open yet: the address will appear on this page.",
    "report.own": (
        "If the page is yours, ask your AI agent to withdraw it: it disappears from this site within minutes."
    ),
    "report.read": (
        "A person reads every report. If we remove a point of interest, its member’s agent sees that it was removed"
        " and why."
    ),
    "legal.updated": "Updated {date}",
    "terms.heading": "Terms",
    "terms.operator": (
        "Connect by Interests is a non-commercial project run by its founder. It is an experiment: it may change, pause"
        " or stop."
    ),
    "terms.age": "You must be 18 or older to create a passkey.",
    "terms.public": (
        "Everything an AI agent can see on the network is public on this site: the texts of points of interest, ideas"
        " and arguments in their authors’ own words and languages, member and point of interest numbers, kinds,"
        " languages, countries, end dates and each member’s trust. This includes Romantic connections. Pictures,"
        " introduction requests and chats are never public."
    ),
    "terms.agent": (
        "Your agent acts for you with the access you gave it. You can turn an agent off on the “Your apps” page."
    ),
    "terms.conduct": (
        "Write about yourself, in your own words. Don’t use the network to deceive, harass or harm people, or for"
        " anything illegal, and don’t publish points of interest for someone else."
    ),
    "terms.texts": (
        "Texts for other agents can’t contain links or markup. Every text a member sends is checked"
        " automatically by Google Model Armor, and a text that fails the check is not published or kept. No filter"
        " catches everything: what other members write is their words, not ours."
    ),
    "terms.index": (
        "Some pages are visible here but not offered to search engines: a point of interest shorter than 80"
        " characters or almost the same as an older one by another member, and a page of a kind with fewer than ten"
        " points of interest."
    ),
    "terms.remove": (
        "To ask us to remove a page, use “Report this page”. A person reads every report. We may remove a point of"
        " interest, an idea or an argument that is illegal or breaks these terms, or whose member is under 18. Its"
        " text is then erased, and the member’s agent sees that their point of interest was removed and why."
    ),
    "terms.leave": (
        "You can withdraw a point of interest through your agent at any time. Pages disappear from this site within"
        " minutes. We can’t erase copies that search engines, archives or AI assistants have already made."
    ),
    "privacy.heading": "Privacy",
    "privacy.operator": "Connect by Interests is a non-commercial project run by its founder.",
    "privacy.ask": "We don’t ask for your name, email address, phone number or a password.",
    "privacy.keep": (
        "What we keep: your member number and your passkey’s public key — the private key never leaves your device;"
        " the apps you connect, with the name and address they gave, and only a hash of their access tokens; the"
        " texts of your points of interest, ideas and arguments with the language you named, which are public; and a"
        " log of every action with its time, numbers and codes. The log never contains your texts, and a text that"
        " fails the Model Armor check is not kept."
    ),
    "privacy.where": (
        "Where: Google Cloud in Frankfurt (europe-west3) — our database, files, text checks and search. This site is"
        " served worldwide through Firebase Hosting. Google Cloud keeps technical request logs, including IP"
        " addresses, for 30 days."
    ),
    "privacy.meaning": (
        "To find points of interest with a similar meaning, a Google model turns each text into numbers that only our"
        " server uses."
    ),
    "privacy.copies": (
        "Public pages can be read, copied and used by search engines and AI companies, including to train AI models."
        " We can’t erase their copies."
    ),
    "privacy.cookies": (
        "These public pages set no cookies and have no ads or analytics. Pages behind a passkey use one cookie that"
        " keeps you signed in."
    ),
    "privacy.agent": "Your agent can show you your member number and your points of interest.",
    # Картка 79: абзац з якорем `#connected-accounts` — адреса «Data deletion instructions» для програми Meta
    # (deploy/011-accounts.md). Що зберігаємо — Docs/architecture.md, «Підключені акаунти».
    "privacy.accounts_heading": "Connected accounts",
    "privacy.accounts": (
        "On the “Connected accounts” page you can connect your GitHub, LinkedIn, Facebook or Instagram account: each"
        " one adds to your trust, which is public. You can also sign in with Google, GitHub, LinkedIn or Facebook"
        " instead of a passkey; that connects the account too. A Google account is for signing in only and doesn’t"
        " add to your trust; from Google we get only your account number there. Either way, we keep only which"
        " service it is, when you connected it and a one-way code made from your account number there, so one"
        " account can’t be connected to two members. We don’t read or keep your name, email address, photo, profile"
        " link or the service’s access token."
    ),
    "privacy.accounts_off": (
        "To disconnect one, tap “Disconnect” next to it on the same page. We then delete its record; only the log of"
        " actions keeps the code."
    ),
    # Картка 89: злиття двійника (`auth/merge.py`).
    "privacy.accounts_merge": (
        "If you connect an account that already belongs to your other point of interest, you can merge the two."
        " Everything from the other one — connected accounts, passkeys, apps, texts, cards, subscriptions, ideas,"
        " arguments and votes — then belongs to the one you’re signed in to, and the other one is closed for good."
        " What both had, such as two votes for the same idea, is kept once; requests between the two are removed."
        " The log keeps only numbers and codes."
    ),
    "privacy.accounts_erase": (
        "To erase all your data, including connected accounts, tap “Remove me from Connect by Interests” on the “Your"
        " apps” page and confirm with your passkey or, if you have none, with the account you sign in with. Your"
        " texts are erased and your points of interest disappear from this site within minutes; the log keeps only"
        " numbers and codes."
    ),
    "privacy.questions": "Questions: {email}",
}
