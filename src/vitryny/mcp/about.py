"""Tool `about`: версії сервера й словника. Працює без token."""

from collections.abc import Mapping

from vitryny import vocab
from vitryny.auth.token import Access
from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Num
from vitryny.store import db


def about(_access: Access | None, _: Mapping[str, object]) -> Value:
    with db.connect() as conn:
        version = vocab.version(conn)
    return {"server": Fixed("version"), "vocab": Num(version, 0, vocab.VERSION_HI)}
