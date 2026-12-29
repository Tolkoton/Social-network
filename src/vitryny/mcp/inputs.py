"""Замок 1: аргументи tool перевіряються за її схемою до обробника.

Відмова — код і, якщо поле наше, його назва зі схеми. Невідоме поле — `field` з `field: null`: назви, що прийшла,
відмова не повторює.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from vitryny.out.encode import Value
from vitryny.out.errors import ErrorCode, FieldName, Refusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Code, Flag, Num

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


@dataclass(frozen=True)
class CodeListField:
    """Список різних кодів із переліку, що читається щоразу (`codes` — чинні коди, напр. теми з бази), і кодів
    `alone`, які стоять лише самі. Не список чи не рядок у ньому — `type`; менше `least` кодів — `range`; код не з
    переліку, повтор чи код `alone` разом з іншими — `code`. Порожній список годиться, коли `least` — 0.

    У схемі — `enum` чинних кодів і кодів `alone`, `uniqueItems`, а з `least` — ще `minItems`.
    """

    codes: Callable[[], tuple[str, ...]]
    alone: tuple[str, ...] = ()
    least: int = 0

    def schema(self) -> Value:
        schema: dict[str, Value] = {
            "type": Fixed("schema.type.array"),
            "items": {
                "type": Fixed("schema.type.string"),
                "enum": tuple(Code(code) for code in (*self.codes(), *self.alone)),
            },
            "uniqueItems": Flag(True),
        }
        if self.least:
            schema["minItems"] = Num(self.least, 0, _SCHEMA_HI)
        return schema

    def check(self, value: object) -> ErrorCode | None:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return ErrorCode.TYPE
        if len(value) < self.least:
            return ErrorCode.RANGE
        if len(set(value)) != len(value):
            return ErrorCode.CODE
        if any(item in self.alone for item in value):
            return None if len(value) == 1 else ErrorCode.CODE
        known = frozenset(self.codes())
        if any(item not in known for item in value):
            return ErrorCode.CODE
        return None


@dataclass(frozen=True)
class ChoiceField:
    """Один код із переліку, що читається щоразу (`codes` — чинні коди, напр. теми з бази чи мови словника).
    Не рядок — `type`, код не з переліку — `code`. У схемі — `enum` чинних кодів (картка 28)."""

    codes: Callable[[], tuple[str, ...]]

    def schema(self) -> Value:
        return {"type": Fixed("schema.type.string"), "enum": tuple(Code(code) for code in self.codes())}

    def check(self, value: object) -> ErrorCode | None:
        if not isinstance(value, str):
            return ErrorCode.TYPE
        if value not in self.codes():
            return ErrorCode.CODE
        return None


@dataclass(frozen=True)
class IntPairField:
    """Два різні цілі в `lo..hi` (картка 28: `combines`). Не список двох цілих чи однакові — `type`, поза межами —
    `range`."""

    lo: int
    hi: int

    def schema(self) -> Value:
        return {
            "type": Fixed("schema.type.array"),
            "items": IntField(self.lo, self.hi).schema(),
            "minItems": Num(2, 0, 2),
            "maxItems": Num(2, 0, 2),
            "uniqueItems": Flag(True),
        }

    def check(self, value: object) -> ErrorCode | None:
        if not isinstance(value, list) or len(value) != 2:
            return ErrorCode.TYPE
        if any(isinstance(item, bool) or not isinstance(item, int) for item in value) or value[0] == value[1]:
            return ErrorCode.TYPE
        if any(not self.lo <= item <= self.hi for item in value):
            return ErrorCode.RANGE
        return None


@dataclass(frozen=True)
class IntChoiceField:
    """Одне ціле з переліку `choices` (картка 39: строк картки з `CARD_TERMS`). Не ціле — `type`, не з переліку —
    `range`. У схемі — `enum` цілих."""

    choices: tuple[int, ...]

    def schema(self) -> Value:
        return {
            "type": Fixed("schema.type.integer"),
            "enum": tuple(Num(choice, _SCHEMA_LO, _SCHEMA_HI) for choice in self.choices),
        }

    def check(self, value: object) -> ErrorCode | None:
        if isinstance(value, bool) or not isinstance(value, int):
            return ErrorCode.TYPE
        if value not in self.choices:
            return ErrorCode.RANGE
        return None


@dataclass(frozen=True)
class BoolField:
    """Так чи ні (картка 54: `confirm.like`). Інше — `type`."""

    def schema(self) -> Value:
        return {"type": Fixed("schema.type.boolean")}

    def check(self, value: object) -> ErrorCode | None:
        return None if isinstance(value, bool) else ErrorCode.TYPE


type Field = (
    IntField | TextField | CodeField | CodeListField | ChoiceField | IntPairField | IntChoiceField | BoolField
)


@dataclass(frozen=True)
class Schema:
    """Поля tool: назва нашого поля → вид. Інших полів схема не приймає (`additionalProperties: false`).

    `required` — поля, без яких виклику немає (у схемі — `required`); поля немає — `type` з його назвою.
    """

    fields: Mapping[str, Field]
    required: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in self.fields:
            FieldName(name)
        if any(name not in self.fields for name in self.required):
            raise ValueError("Schema: required не з полів")

    def json_schema(self) -> Value:
        schema: dict[str, Value] = {
            "type": Fixed("schema.type.object"),
            "properties": {name: field.schema() for name, field in self.fields.items()},
            "additionalProperties": Flag(False),
        }
        if self.required:
            schema["required"] = tuple(FieldName(name) for name in self.required)
        return schema


def check(schema: Schema, arguments: Mapping[str, object]) -> Refusal | None:
    """Перша відмова за схемою або None. Спершу — невідомі поля, тоді вид кожного нашого поля."""
    if any(name not in schema.fields for name in arguments):
        return Refusal(ErrorCode.FIELD)
    for name in schema.required:
        if name not in arguments:
            return Refusal(ErrorCode.TYPE, name)
    for name, field in schema.fields.items():
        if name in arguments:
            code = field.check(arguments[name])
            if code is not None:
                return Refusal(code, name)
    return None
