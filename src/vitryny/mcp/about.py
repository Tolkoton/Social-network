"""Tool `about`: версії сервера й словника. Працює без token."""

from collections.abc import Mapping

from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Num

_VOCAB_HI = 2**31 - 1


def about(_access: Access | None, _: Mapping[str, object]) -> Value:
    # Версія словника — 0, доки немає таблиці `code`.
    return {"server": Fixed("version"), "vocab": Num(0, 0, _VOCAB_HI)}
