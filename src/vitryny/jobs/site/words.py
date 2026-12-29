"""Слова відкритого сайту (картка 65; Docs/page-words.md, розділ «Сайт» — English дослівно).

Погоджено з карткою 65: власник 2026-12-27, «Добре, а що там черга рухається? Напишеш картки, кидай їх в продакшн, в
чергу.» (Docs/answers.md). Сайт лише англійською, вітрина — point of interest, мережа — Connect by Interests.
`{…}` — місця, які заповнює `jobs/site/frame.py: word` лише значеннями сервера (`Label`, `Code`, `Id`, `Day`, `Num`,
кортеж `Label`), екранованими. `month.1`…`month.12` і `date` — дата словами («27 December 2026»), `list.sep` —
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
    "missing.title": "Page not found",
    "missing.line": "This page doesn’t exist, or its point of interest was withdrawn or has expired.",
}
