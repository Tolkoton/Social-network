"""Типи значень виходу. Кожен тримає лише те, що склав сервер."""

import re
from dataclasses import dataclass

from vitryny.base import config

_PATH = re.compile(r"(?:/[A-Za-z0-9._~/-]*)?")
_ECHO_TEXT = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ECHO_INT = 2**53 - 1


@dataclass(frozen=True)
class Num:
    """Ціле в межах `lo..hi`, які задав сервер. Не ціле — TypeError, поза межами — ValueError, обидва без значення."""

    value: int
    lo: int
    hi: int

    def __post_init__(self) -> None:
        for part in (self.value, self.lo, self.hi):
            if isinstance(part, bool) or not isinstance(part, int):
                raise TypeError("Num: не ціле")
        if not self.lo <= self.value <= self.hi:
            raise ValueError("Num: поза межами")


@dataclass(frozen=True)
class Flag:
    """Так чи ні."""

    value: bool

    def __post_init__(self) -> None:
        if not isinstance(self.value, bool):
            raise TypeError("Flag: не так і не ні")


class EchoRefused(ValueError):
    """Значення програми не годиться, щоб повернути його їй самій."""


@dataclass(frozen=True)
class Echo:
    """Значення програми, яке протокол велить повернути їй самій: `id` запиту JSON-RPC (далі так підуть
    `redirect_uris` і `state`; canary знає ці місця як виняток).

    Повертається лише у відповідь на той самий запит, у журнал і вивід сервера не йде.
    Для `id`: ціле в ±(2^53−1) або рядок 1–64 знаки `[A-Za-z0-9_-]`.
    """

    value: int | str

    def __post_init__(self) -> None:
        value = self.value
        if isinstance(value, bool):
            raise EchoRefused("Echo: не ціле і не рядок")
        if isinstance(value, int):
            if not -_ECHO_INT <= value <= _ECHO_INT:
                raise EchoRefused("Echo: ціле поза межами")
            return
        if not isinstance(value, str) or _ECHO_TEXT.fullmatch(value) is None:
            raise EchoRefused("Echo: рядок не з [A-Za-z0-9_-] чи довший за 64")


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
