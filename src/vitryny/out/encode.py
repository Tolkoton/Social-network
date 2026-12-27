"""Один вихід (замок 4): кожна відповідь JSON складається тут із типів `out`, без типу «довільний рядок».

`Code`, `Num`, `Flag`, `Id`, `Day`, `Moment` (Docs/conventions.md, «Вихід») стануть у `Value`, коли їх дасть
`out/values.py`; поки що їх немає.
"""

import json
import re
from collections.abc import Mapping

from starlette.responses import Response

from vitryny.out.errors import ErrorCode, FieldName
from vitryny.out.texts import Fixed
from vitryny.out.values import Link

# Не `Sequence`: `str` теж `Sequence`, і mypy пропустив би його.
type Value = ErrorCode | FieldName | Link | Fixed | None | tuple[Value, ...] | Mapping[str, Value]
type HeaderValue = Fixed | Link | tuple[Fixed | Link, ...]

_FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_HEADER_NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,63}")
_JSON = "application/json"

type _Plain = str | None | list[_Plain] | dict[str, _Plain]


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


def _plain(value: object) -> _Plain:
    # ErrorCode — підклас str, тож перевіряється раніше за відмову для str.
    if value is None:
        return None
    if isinstance(value, ErrorCode):
        return value.value
    if isinstance(value, FieldName):
        return value.name
    if isinstance(value, Fixed):
        return value.text
    if isinstance(value, Link):
        return value.url
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        plain: dict[str, _Plain] = {}
        for key, item in value.items():
            if not isinstance(key, str) or _FIELD_NAME.fullmatch(key) is None:
                raise TypeError("encode: ключ запису — не назва нашого поля")
            plain[key] = _plain(item)
        return plain
    raise TypeError(f"encode: тип {type(value).__name__} не тип виходу")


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
