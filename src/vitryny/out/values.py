"""Типи значень виходу. Кожен тримає лише те, що склав сервер."""

import re
from dataclasses import dataclass

from vitryny.base import config

_PATH = re.compile(r"(?:/[A-Za-z0-9._~/-]*)?")


class LinkRefused(ValueError):
    """Посилання не складається: шлях не наш або BASE_URL порожній."""


@dataclass(frozen=True)
class Link:
    """`BASE_URL` + шлях, який склав сервер: лише `[A-Za-z0-9._~/-]`, починається з `/`.

    Порожній шлях — сама адреса `BASE_URL` (так її вимагають `authorization_servers` і `issuer`).
    """

    path: str

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or _PATH.fullmatch(self.path) is None:
            raise LinkRefused("Link: шлях не з [A-Za-z0-9._~/-] або не починається з /")

    @property
    def url(self) -> str:
        base_url = config.load().base_url
        if not base_url:
            raise LinkRefused("Link: BASE_URL порожній")
        return base_url + self.path
