"""Типи значень виходу. Кожен тримає лише те, що склав сервер."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import Enum
from urllib.parse import urlsplit

from vitryny.base import config, ids, plain

_PATH = re.compile(r"(?:/[A-Za-z0-9._~/-]*)?")
# base64url 32 байтів без `=`: 43 знаки, останній — з 16 (низькі 2 біти нульові).
_SECRET = re.compile(r"[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]")
# Печатка сервера (`auth/flow.py`): base64url тіла, крапка, base64url HMAC-SHA256 (32 байти).
_SEALED = re.compile(r"[A-Za-z0-9_-]{1,4096}\.[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]")
# Код словника — малими; код країни ISO 3166-1 alpha-2 — рівно дві великі (`PT` у відповіді `search`, Docs/flow.md).
_CODE = re.compile(r"[a-z0-9_.-]{1,64}|[A-Z]{2}")


@dataclass(frozen=True)
class Code:
    """Код: латиниця малими, цифри, `_`, `.`, `-`, 1–64 знаки, або рівно дві великі латинські (країна, `PT`).

    Коди словника видає `vocab`.

    Не рядок — TypeError, не той рядок — ValueError, обидва без значення.
    """

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("Code: не рядок")
        if _CODE.fullmatch(self.value) is None:
            raise ValueError("Code: не [a-z0-9_.-] до 64 і не [A-Z]{2}")


@dataclass(frozen=True)
class Label:
    """Наша назва коду (чи фраза для речення): непорожній рядок без керівних знаків (категорія Unicode `C…`).

    Пишемо її ми — у `vocab/data` (коди) чи `settings/start.py` (теми); видає лише `vocab` і `workshop/topics.py`.
    Не рядок — TypeError, порожній чи з керівним знаком — ValueError, обидва без значення.
    """

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("Label: не рядок")
        if not self.value.strip() or any(unicodedata.category(char).startswith("C") for char in self.value):
            raise ValueError("Label: порожня чи з керівним знаком")


@dataclass(frozen=True)
class Title:
    """Заголовок результату пошуку (картка 42; Docs/architecture.md, «Як працює пошук»): назва виду, назва країни
    (коли є) і коди мов — лише наші назви й коди, чужого тексту в ньому немає. У JSON — рядок
    «Interests · Ukraine · uk, en». Не ті типи чи порожні мови — TypeError чи ValueError без значення."""

    kind: Label
    country: Label | None
    langs: tuple[Code, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.kind, Label) or not (self.country is None or isinstance(self.country, Label)):
            raise TypeError("Title: назви — не Label")
        if not isinstance(self.langs, tuple) or not all(isinstance(code, Code) for code in self.langs):
            raise TypeError("Title: мови — не Code")
        if not self.langs:
            raise ValueError("Title: без мов")

    @property
    def text(self) -> str:
        parts = [self.kind.value, *(() if self.country is None else (self.country.value,))]
        return " · ".join([*parts, ", ".join(code.value for code in self.langs)])


@dataclass(frozen=True)
class Id:
    """Номер сервера виду `kind` (`base/ids.py`); не той вид чи формат — ValueError без значення."""

    kind: str
    value: str

    def __post_init__(self) -> None:
        ids.parse(self.kind, self.value)


@dataclass(frozen=True)
class MemberText:
    """Текст іншого учасника для agent (картка 01b): лише під ключем `member_text` (`out/encode.py`), з реченням
    сервера `member_text.notice`. Складає його лише `human/member.py: member_text` — з тексту, що пройшов Model Armor.

    `text` — непорожній рядок, що проходить `base/plain.py: fault` (без посилань, розмітки й керівних знаків);
    `lang` — код мови; `author` — вітрина `a-`. Не той тип — TypeError, не те значення — ValueError, обидва без значення.
    """

    text: str
    lang: Code
    author: Id

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not isinstance(self.lang, Code) or not isinstance(self.author, Id):
            raise TypeError("MemberText: не рядок, Code і Id")
        if self.author.kind != "a":
            raise ValueError("MemberText: автор не вітрина a-")
        if not self.text.strip() or plain.fault(self.text) is not None:
            raise ValueError("MemberText: порожній чи не простий текст")


@dataclass(frozen=True)
class Day:
    """День без часу; не дата (і datetime) — TypeError."""

    value: date

    def __post_init__(self) -> None:
        if isinstance(self.value, datetime) or not isinstance(self.value, date):
            raise TypeError("Day: не дата")


@dataclass(frozen=True)
class Moment:
    """Мить часу лише з поясом UTC. Не datetime — TypeError, інший пояс чи без поясу — ValueError."""

    value: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.value, datetime):
            raise TypeError("Moment: не час")
        if self.value.tzinfo is not UTC:
            raise ValueError("Moment: не в UTC")


_ECHO_TEXT = re.compile(r"[A-Za-z0-9_-]{1,64}")
# RFC 3986: unreserved, reserved без `#`, і `%` для кодування.
_ECHO_URI = re.compile(r"[A-Za-z0-9._~:/?\[\]@!$&'()*+,;=%-]{1,512}")
# RFC 6749, додаток A.5: state = 1*VSCHAR, VSCHAR = %x20-7E; довжину обмежує сервер.
_ECHO_STATE = re.compile(r"[\x20-\x7e]{1,512}")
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


class EchoForm(Enum):
    """Котре з місць протоколу: від нього залежить, яке значення `Echo` приймає."""

    ID = "id"  # `id` запиту JSON-RPC
    REDIRECT_URI = "redirect_uri"  # адреса з `redirect_uris` реєстрації RFC 7591
    STATE = "state"  # `state` запиту authorize, RFC 6749


@dataclass(frozen=True)
class Echo:
    """Значення програми, яке протокол велить повернути їй самій: `id` запиту JSON-RPC, `redirect_uris`
    реєстрації й `state` запиту authorize (canary знає ці місця як виняток).

    Повертається лише у відповідь на той самий запит, у журнал і вивід сервера не йде.
    Для `id`: ціле в ±(2^53−1) або рядок 1–64 знаки `[A-Za-z0-9_-]`. Для адреси: рядок 1–512 знаків
    із дозволених у URI RFC 3986, без `#`; чи адреса годиться для входу, вирішує `auth`.
    Для `state`: рядок 1–512 знаків VSCHAR (%x20–7E, RFC 6749).
    """

    value: int | str
    form: EchoForm = EchoForm.ID

    def __post_init__(self) -> None:
        value = self.value
        if self.form is EchoForm.REDIRECT_URI:
            if not isinstance(value, str) or _ECHO_URI.fullmatch(value) is None:
                raise EchoRefused("Echo: адреса не з дозволених знаків URI чи довша за 512")
            return
        if self.form is EchoForm.STATE:
            if not isinstance(value, str) or _ECHO_STATE.fullmatch(value) is None:
                raise EchoRefused("Echo: state не з VSCHAR чи довший за 512")
            return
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


@dataclass(frozen=True)
class SiteLink:
    """`SITE_URL` + шлях, який склав сервер (картка 65): адреса сторінки відкритого сайту, як `Link` від `BASE_URL`.

    Шлях — лише `[A-Za-z0-9._~/-]`, починається з `/`; порожній SITE_URL — LinkRefused.
    """

    path: str

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or _PATH.fullmatch(self.path) is None:
            raise LinkRefused("SiteLink: шлях не з [A-Za-z0-9._~/-] або не починається з /")

    @property
    def url(self) -> str:
        site_url = config.load().site_url
        if not site_url:
            raise LinkRefused("SiteLink: SITE_URL порожній")
        return site_url + self.path


@dataclass(frozen=True)
class Secret:
    """Разовий рядок сервера для програми чи телефона: 32 байти base64url (`base/ids.py: secret`), 43 знаки.

    Ним код (а з карткою 12 — token) іде програмі й challenge — телефону. У журнал і вивід сервера не йде.
    Не такий рядок — ValueError без значення.
    """

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or _SECRET.fullmatch(self.value) is None:
            raise ValueError("Secret: не 32 байти base64url")


@dataclass(frozen=True)
class Sealed:
    """Печатка сервера (`auth/flow.py`): base64url тіла, крапка, base64url підпису. Не такий рядок — ValueError."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or _SEALED.fullmatch(self.value) is None:
            raise ValueError("Sealed: не печатка сервера")


@dataclass(frozen=True)
class Host:
    """rp id WebAuthn: `RP_ID` (картка 22: домен, на якому стоїть хост `BASE_URL`) чи, коли він порожній, хост
    `BASE_URL`. Порожній BASE_URL — LinkRefused."""

    @property
    def name(self) -> str:
        host = urlsplit(Link("").url).hostname
        if not host:
            raise LinkRefused("Host: у BASE_URL немає хоста")
        return config.load().rp_id.lower() or host
