"""Один вихід (замок 4): кожна відповідь JSON складається тут із типів `out`, без типу «довільний рядок».

Перехід на адресу програми (`Location` з кодом після passkey) складає лише `redirect_response`
з `Echo`, `Fixed`, `Secret` і `Link` (`iss`). Параметри створення passkey для телефона — теж запис `out`: challenge і `user.id` —
`Secret`, rp id — `Host`, печатка церемонії — `Sealed`.

Текст іншого учасника — лише `MemberText` і лише під ключем `member_text` (картка 01b): `{"text", "lang", "author",
"notice"}`, де `notice` — речення сервера `member_text.notice`. `MemberText` під іншим ключем, у переліку чи сам по
собі, і під ключем `member_text` — що завгодно інше, ніж `MemberText`, — TypeError.

`Day` — день ISO 8601 (`РРРР-ММ-ДД`): `come_back` у `news` (картка 30). `Moment` уже є в `out/values.py`
(Docs/conventions.md, «Вихід»); у `Value` він стане з першою tool, яка його віддасть. `Code` і `Label` віддає
`vocab` (коди) і `workshop/topics.py` (теми). `Id` віддає реєстрація програми (`client_id`). `Title` — заголовок
результату `search` з назв `vocab` і кодів мов (картка 42). `SiteLink` — адреса сторінки відкритого сайту від
`SITE_URL` (`page` у `card_publish` і `me`, картка 65).
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from starlette.responses import Response

from vitryny.out.errors import ErrorCode, FieldName
from vitryny.out.texts import Filled, Fixed
from vitryny.out.values import (
    Code,
    Day,
    Echo,
    EchoForm,
    Flag,
    Host,
    Id,
    Label,
    Link,
    MemberText,
    Num,
    Sealed,
    Secret,
    SiteLink,
    Title,
)

# Не `Sequence`: `str` теж `Sequence`, і mypy пропустив би його.
type Value = (
    ErrorCode
    | FieldName
    | Code
    | Label
    | Link
    | SiteLink
    | Fixed
    | Filled
    | Num
    | Flag
    | Day
    | Echo
    | Id
    | Secret
    | Sealed
    | Host
    | MemberText
    | Title
    | Encoded
    | None
    | tuple[Value, ...]
    | Mapping[str, Value]
)
type HeaderValue = Fixed | Link | tuple[Fixed | Link, ...]

_FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_HEADER_NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,63}")
# Ключі протоколів, які пишуться camelCase (MCP, MCP Apps, JSON Schema, WebAuthn); решта ключів — назви наших полів.
_PROTOCOL_KEYS = frozenset(
    {
        "_meta",
        "connectDomains",
        "mimeType",
        "resourceDomains",
        "resourceUri",
        "additionalProperties",
        "inputSchema",
        "isError",
        "maxLength",
        "maxItems",
        "minItems",
        "protocolVersion",
        "serverInfo",
        "structuredContent",
        "uniqueItems",
        "allowCredentials",
        "authenticatorSelection",
        "displayName",
        "excludeCredentials",
        "pubKeyCredParams",
        "requireResidentKey",
        "residentKey",
        "rpId",
        "userVerification",
    }
)
_REDIRECTS = frozenset({302, 303})
_JSON = "application/json"
MEMBER_TEXT = "member_text"

type _Plain = str | int | bool | None | list[_Plain] | dict[str, _Plain]


@dataclass(frozen=True)
class Encoded:
    """Запис `out`, складений `encode` у рядок JSON: так MCP кладе той самий запис у блок `text`."""

    record: Value


def encode(record: Value) -> bytes:
    """JSON (UTF-8, `ensure_ascii=False`). `str`, `bytes`, голе `int` чи `float`, будь-що інше — TypeError без значення."""
    return json.dumps(_plain(record), ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def json_response(record: Value, status: int = 200, headers: Mapping[str, HeaderValue] | None = None) -> Response:
    """Єдиний спосіб віддати JSON. Значення заголовків — із `Fixed` і `Link`."""
    return Response(
        content=encode(record),
        status_code=status,
        headers={name: _header(name, value) for name, value in (headers or {}).items()},
        media_type=_JSON,
    )


def redirect_response(to: Echo, query: Mapping[str, Fixed | Echo | Secret | Link], status: int = 302) -> Response:
    """302 (чи 303 — після POST форми) на адресу програми (`Echo` адреси) з полями рядка запиту:
    `Fixed`, `Echo` `state`, `Secret` (одноразовий код) чи `Link` (`iss` — адреса сервера, RFC 9207). Тіла немає.

    Рядок запиту адреси, якщо він є, лишається: поля дописуються через `&` (RFC 6749, розділ 3.1.2).
    """
    if not isinstance(to, Echo) or to.form is not EchoForm.REDIRECT_URI:
        raise TypeError("redirect_response: адреса — не Echo адреси")
    if status not in _REDIRECTS:
        raise TypeError("redirect_response: статус не 302 і не 303")
    fields: list[tuple[str, str]] = []
    for name, value in query.items():
        if not isinstance(name, str) or _FIELD_NAME.fullmatch(name) is None:
            raise TypeError("redirect_response: назва поля не наша")
        if isinstance(value, Fixed):
            fields.append((name, value.text))
        elif isinstance(value, Link):
            fields.append((name, value.url))
        elif isinstance(value, Secret) or (
            isinstance(value, Echo) and value.form is EchoForm.STATE and isinstance(value.value, str)
        ):
            fields.append((name, str(value.value)))
        else:
            raise TypeError(f"redirect_response: тип {type(value).__name__} не Fixed, не Echo state, не Secret і не Link")
    base = str(to.value)
    separator = "" if base.endswith(("?", "&")) else "&" if "?" in base else "?"
    return Response(status_code=status, headers={"Location": base + separator + urlencode(fields, quote_via=quote)})


def _plain(value: object) -> _Plain:
    # ErrorCode — підклас str, тож перевіряється раніше за відмову для str.
    if value is None:
        return None
    if isinstance(value, ErrorCode):
        return value.value
    if isinstance(value, FieldName):
        return value.name
    if isinstance(value, Fixed | Filled):
        return value.text
    if isinstance(value, Link | SiteLink):
        return value.url
    if isinstance(value, Code | Label | Num | Flag | Echo | Id | Secret | Sealed):
        return value.value
    if isinstance(value, Host):
        return value.name
    if isinstance(value, Title):
        return value.text
    if isinstance(value, Day):
        return value.value.isoformat()
    if isinstance(value, Encoded):
        return encode(value.record).decode("utf-8")
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        plain: dict[str, _Plain] = {}
        for key, item in value.items():
            if not isinstance(key, str) or (_FIELD_NAME.fullmatch(key) is None and key not in _PROTOCOL_KEYS):
                raise TypeError("encode: ключ запису — не назва нашого поля")
            plain[key] = _member(item) if key == MEMBER_TEXT else _plain(item)
        return plain
    raise TypeError(f"encode: тип {type(value).__name__} не тип виходу")


def _member(value: object) -> _Plain:
    """Значення під ключем `member_text`: лише `MemberText`, з реченням сервера."""
    if not isinstance(value, MemberText):
        raise TypeError("encode: під ключем member_text — не MemberText")
    return {
        "text": value.text,
        "lang": value.lang.value,
        "author": value.author.value,
        "notice": Fixed("member_text.notice").text,
    }


def _header(name: str, value: HeaderValue) -> str:
    if _HEADER_NAME.fullmatch(name) is None:
        raise TypeError("json_response: назва заголовка не наша")
    parts = value if isinstance(value, tuple) else (value,)
    text = ""
    for part in parts:
        if isinstance(part, Fixed):
            text += part.text
        elif isinstance(part, Link):
            text += part.url
        else:
            raise TypeError(f"json_response: тип {type(part).__name__} не Fixed і не Link")
    return text
