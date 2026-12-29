"""Слова відкритого сайту (картка 65; Docs/page-words.md, розділ «Сайт» — English дослівно).

Погоджено з карткою 65 (`card.title`, `card.ask*`, `card.connect`, `card.similar`, `card.report`, `crumb.*`,
`list.item` — з карткою 66; `kind.*`, `count.*`, `llms.*` — з карткою 67): власник 2026-12-27, «Добре, а що там черга рухається? Напишеш картки, кидай їх в продакшн, в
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
}
