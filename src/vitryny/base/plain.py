"""Простий текст учасника (картка 01b): без посилань, без розмітки, без керівних знаків.

`fault(text)` — що не так (`link`, `markup`, `control`) або None. Посилання — `://`, `www.`, `mailto:`, адреса
пошти, «слово.зона/…»; голий домен без шляху (`example.com`) ловить фільтр `malicious_uris` Model Armor, не тут.
Розмітка — `<` перед літерою, `/`, `!` чи `?`; сутність `&…;`; посилання Markdown `](`. Керівні знаки — категорія
Unicode `Cc`, крім `\\n`, і знаки напрямку U+202A–U+202E, U+2066–U+2069. Кличуть `human/put.py: put_text` (до
Model Armor) і `out/values.py: MemberText` (на виході). Причина — наш код; тексту вона не несе.
"""

import re
import unicodedata

LINK = "link"
MARKUP = "markup"
CONTROL = "control"

_LINKS = re.compile(
    r"://|www\.|mailto:|[^\s@<>]+@[^\s@<>]+\.[^\W\d_]{2,}|[\w-]+\.[^\W\d_]{2,}/",
    re.IGNORECASE,
)
_MARKUP = re.compile(r"<(?:[^\W\d_]|[/!?])|&(?:#[0-9]+|#x[0-9a-f]+|[a-z][a-z0-9]*);|\]\(", re.IGNORECASE)
_DIRECTION = frozenset(chr(code) for code in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))


def fault(text: str) -> str | None:
    """`link`, `markup` чи `control`, якщо текст їх має; простий текст — None. Не рядок — TypeError без значення."""
    if not isinstance(text, str):
        raise TypeError("fault: не рядок")
    if any((char != "\n" and unicodedata.category(char) == "Cc") or char in _DIRECTION for char in text):
        return CONTROL
    if _LINKS.search(text) is not None:
        return LINK
    if _MARKUP.search(text) is not None:
        return MARKUP
    return None
