"""Текст іншого учасника в HTML (картки 01b і 65): одне місце для сторінок під passkey (`pages/frame.py`) і відкритого
сайту (`jobs/site/`).

`member(value, chars=None)` — елемент `<div class="member-text" data-member-text data-author="a-…" lang="…">`:
текст екрановано (з лапками), переноси — `<br>`; з `chars` — лише перші слова до `chars` знаків разом із «…»
(уривки сторінок видів і схожих, картки 66–67). `excerpt(value, chars)` — та сама обрізка без розмітки й без
екранування: `<title>` і description сторінки картки (картка 66) екранує той, хто їх складає. Обидва беруть лише
`MemberText` (складає його лише `human/member.py: member_text`), інше — TypeError. canary знає елемент
`data-member-text` як законне місце мітки.

`cut(text, chars)` — обрізка по слову: текст, що вміщається, — як є; довший — по останньому пробілу в межі (слово без
пробілу — по знаку) і з «…» (підсумок `search`, картка 42, — `human/member.py: summary`).
"""

from html import escape

from vitryny.out.values import MemberText

ELLIPSIS = "…"


def cut(text: str, chars: int) -> str:
    """Перші слова тексту до `chars` знаків разом із «…»; текст, що вміщається, — як є."""
    if len(text) <= chars:
        return text
    head = text[: chars - len(ELLIPSIS)]
    trimmed = head.rstrip()
    space = max(trimmed.rfind(" "), trimmed.rfind("\n"), trimmed.rfind("\t"))
    if space > 0 and not text[len(head)].isspace():
        trimmed = trimmed[:space]
    return trimmed.rstrip() + ELLIPSIS


def member(value: MemberText, chars: int | None = None) -> str:
    """Текст іншого учасника для сторінки: елемент `data-member-text` з автором і мовою, текст екрановано."""
    if not isinstance(value, MemberText):
        raise TypeError("member: не MemberText")
    shown = value.text if chars is None else cut(value.text, chars)
    text = "<br>".join(escape(line, quote=True) for line in shown.split("\n"))
    return (
        f'<div class="member-text" data-member-text data-author="{escape(value.author.value, quote=True)}"'
        f' lang="{escape(value.lang.value, quote=True)}">{text}</div>'
    )


def excerpt(value: MemberText, chars: int) -> str:
    """Перші слова тексту `MemberText` до `chars` знаків з «…», без розмітки; не `MemberText` — TypeError."""
    if not isinstance(value, MemberText):
        raise TypeError("excerpt: не MemberText")
    return cut(value.text, chars)
