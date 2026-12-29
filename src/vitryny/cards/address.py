"""Адреси відкритого сайту (картка 65; Docs/architecture.md, «Сторінка вітрини» і «Сторінки видів»).

`page_path(card)` — `/p/c-730114882061`, без слага: слаг із тексту автора був би чужим текстом в адресі.
`KIND_PATHS` — сторінки видів (складе картка 66): `skill` `/can`, `need` `/looking-for`, `interest` `/interests`,
`dating` `/romantic`, `custom` `/custom`. `page(card)` — `SiteLink` сторінки картки для `card_publish` і `me`;
порожнє `SITE_URL` — None (поля `page` тоді немає). Перевірочна вітрина (`showcase.probe`, картка 42) адресу теж
отримує, хоч на сайті її сторінки не буде.
"""

from vitryny.base import config
from vitryny.out.values import Id, SiteLink

PAGE_PREFIX = "/p/"
KIND_PATHS = {
    "skill": "/can",
    "need": "/looking-for",
    "interest": "/interests",
    "dating": "/romantic",
    "custom": "/custom",
}


def page_path(card: Id) -> str:
    """Шлях сторінки картки `c-…`; не номер c- — ValueError без значення."""
    if not isinstance(card, Id) or card.kind != "c":
        raise ValueError("page_path: не номер c-")
    return PAGE_PREFIX + card.value


def page(card: Id) -> SiteLink | None:
    """Адреса сторінки картки на сайті; порожнє `SITE_URL` — None."""
    if not config.load().site_url:
        return None
    return SiteLink(page_path(card))
