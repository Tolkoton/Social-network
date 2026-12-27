"""Замок 1: аргументи tool перевіряються за її схемою до обробника.

Відмова — код і, якщо поле наше, його назва зі схеми. Невідоме поле — `field` з `field: null`: назви, що прийшла,
відмова не повторює.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, FieldName, Refusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Flag, Num

_SCHEMA_LO, _SCHEMA_HI = -(2**53 - 1), 2**53 - 1


@dataclass(frozen=True)
class IntField:
    """Ціле в `lo..hi`. Інший тип — `type`, поза межами — `range`."""

    lo: int
    hi: int

    def schema(self) -> Value:
        return {
            "type": Fixed("schema.type.integer"),
            "minimum": Num(self.lo, _SCHEMA_LO, _SCHEMA_HI),
            "maximum": Num(self.hi, _SCHEMA_LO, _SCHEMA_HI),
        }

    def check(self, value: object) -> ErrorCode | None:
        if isinstance(value, bool) or not isinstance(value, int):
            return ErrorCode.TYPE
        if not self.lo <= value <= self.hi:
            return ErrorCode.RANGE
        return None


@dataclass(frozen=True)
class TextField:
    """Рядок до `max_length` знаків. Інший тип — `type`, довший — `length`."""

    max_length: int

    def schema(self) -> Value:
        return {"type": Fixed("schema.type.string"), "maxLength": Num(self.max_length, 0, _SCHEMA_HI)}

    def check(self, value: object) -> ErrorCode | None:
        if not isinstance(value, str):
            return ErrorCode.TYPE
        if len(value) > self.max_length:
            return ErrorCode.LENGTH
        return None


@dataclass(frozen=True)
class CodeField:
    """Код із закритого переліку. Інший тип — `type`, код не з переліку — `code`.

    Перелік у схему не йде: коди й назви agent бере з tool `vocab`.
    """

    codes: frozenset[str]

    def schema(self) -> Value:
        return {"type": Fixed("schema.type.string")}

    def check(self, value: object) -> ErrorCode | None:
        if not isinstance(value, str):
            return ErrorCode.TYPE
        if value not in self.codes:
            return ErrorCode.CODE
        return None


type Field = IntField | TextField | CodeField


@dataclass(frozen=True)
class Schema:
    """Поля tool: назва нашого поля → вид. Інших полів схема не приймає (`additionalProperties: false`)."""

    fields: Mapping[str, Field]

    def __post_init__(self) -> None:
        for name in self.fields:
            FieldName(name)

    def json_schema(self) -> Value:
        return {
            "type": Fixed("schema.type.object"),
            "properties": {name: field.schema() for name, field in self.fields.items()},
            "additionalProperties": Flag(False),
        }


def check(schema: Schema, arguments: Mapping[str, object]) -> Refusal | None:
    """Перша відмова за схемою або None. Спершу — невідомі поля, тоді вид кожного нашого поля."""
    if any(name not in schema.fields for name in arguments):
        return Refusal(ErrorCode.FIELD)
    for name, field in schema.fields.items():
        if name in arguments:
            code = field.check(arguments[name])
            if code is not None:
                return Refusal(code, name)
    return None
