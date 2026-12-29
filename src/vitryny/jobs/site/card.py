"""`<title>` і description сторінки картки (картка 66; Docs/architecture.md, «Текст автора на сторінках»).

`title(kind, value) -> frame.Title` — єдине місце, де текст автора стоїть на сайті поза `data-member-text`: слово
`card.title` («{kind}: {words}») з назвою виду й перших слів тексту (`out/html.py: excerpt`, обрізка по слову з «…»),
так, щоб усе слово було не довше `TITLE_CHARS` (у `<title>`, перед назвою сайту) і `DESCRIPTION_CHARS` (description).
Місця заповнює сама: `frame.word` рядка не бере. Екранує `frame.document`. `kind` не `Label` чи `value` не
`MemberText` — TypeError. Сторінки видів (картка 67) складають `Title` лише зі слів і чисел.
"""

from vitryny.jobs.site.frame import Title
from vitryny.jobs.site.words import WORDS
from vitryny.out import html
from vitryny.out.values import Label, MemberText
from vitryny.settings.start import DESCRIPTION_CHARS, TITLE_CHARS


def _line(kind: Label, value: MemberText, chars: int) -> str:
    template = WORDS["card.title"]
    room = chars - len(template.format(kind=kind.value, words=""))
    return template.format(kind=kind.value, words=html.excerpt(value, max(room, len(html.ELLIPSIS) + 1)))


def title(kind: Label, value: MemberText) -> Title:
    """`<title>` і description сторінки картки (див. опис модуля)."""
    if not isinstance(kind, Label):
        raise TypeError("title: вид не Label")
    if not isinstance(value, MemberText):
        raise TypeError("title: не MemberText")
    return Title(_line(kind, value, TITLE_CHARS), _line(kind, value, DESCRIPTION_CHARS))
