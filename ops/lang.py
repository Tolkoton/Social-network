"""`vn lang`: чи немає кирилиці в тому, що сервер віддає людям і agents (Docs/conventions.md, «Правила»).

Джерела: значення `WORDS` (`pages/words.py`) і `TEXTS` (`out/texts.py`); `label` і `phrase` кожного коду
`src/vitryny/vocab/data/*.toml` (через `ops/vocab.py: read` — коментарі TOML не беруться); текст
`pages/static/*.js` і `*.css` поза коментарями (у JS — без `/* … */` і без усього від `//` до кінця рядка, також
після коду; у CSS — без `/* … */`); мова документа `pages/frame.py: document` — `<html lang="en">`; `label` і
`phrase` у таблиці `code` спільної бази; назви тем і важелів `settings/start.py` (`TOPICS`, `LEVERS`) і `label` у
таблицях `topic` і `lever` бази (картка 23). Кирилиця — знак, чия назва Unicode починається з CYRILLIC. Нове джерело
тексту для сервера — дописати сюди.
"""

import re
import unicodedata
from pathlib import Path

import psycopg

from ops import vocab
from vitryny.out.texts import TEXTS
from vitryny.pages import frame
from vitryny.pages.words import WORDS
from vitryny.settings.start import LEVERS, TOPICS
from vitryny.vocab import DATA

Connection = psycopg.Connection[tuple[object, ...]]

_ROOT = Path(__file__).resolve().parent.parent
_STATIC = _ROOT / "src" / "vitryny" / "pages" / "static"
_BLOCK = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE = re.compile(r"//[^\n]*")
_LANG = '<html lang="en">'
_SHOWN = 80  # знаків рядка у знахідці


def cyrillic(text: str) -> bool:
    """Чи є в тексті знак, чия назва Unicode починається з CYRILLIC."""
    return any(unicodedata.name(ch, "").startswith("CYRILLIC") for ch in text)


def _finding(where: str, key: str, text: str) -> str:
    line = " ".join(text.split())
    return f"{where} {key}: {line[:_SHOWN]}{'…' if len(line) > _SHOWN else ''}"


def _blank(match: re.Match[str]) -> str:
    """Коментар — порожнеча з тими самими переносами рядків: номери рядків не зсуваються."""
    return "\n" * match.group(0).count("\n")


def _code_lines(path: Path) -> list[tuple[int, str]]:
    """Рядки файла без коментарів: `/* … */` у JS і CSS, `//` до кінця рядка — лише в JS."""
    text = _BLOCK.sub(_blank, path.read_text(encoding="utf-8"))
    if path.suffix == ".js":
        text = _LINE.sub("", text)
    return list(enumerate(text.split("\n"), start=1))


def files() -> list[str]:
    """Знахідки в коді й файлах словника; порожньо — кирилиці немає."""
    found: list[str] = []
    found += [_finding("src/vitryny/pages/words.py", key, text) for key, text in WORDS.items() if cyrillic(text)]
    found += [_finding("src/vitryny/out/texts.py", key, text) for key, text in TEXTS.items() if cyrillic(text)]
    for code, entry in vocab.read(DATA).items():
        for field, value in (("label", entry.label), ("phrase", entry.phrase)):
            if value is not None and cyrillic(value.value):
                found.append(_finding(f"vocab/data [{entry.grp}]", f"{code} {field}", value.value))
    for path in sorted([*_STATIC.glob("*.js"), *_STATIC.glob("*.css")]):
        for number, line in _code_lines(path):
            if cyrillic(line):
                found.append(_finding(str(path.relative_to(_ROOT)), f"рядок {number}", line))
    found += [_finding("src/vitryny/settings/start.py TOPICS", code, text) for code, text in TOPICS.items() if cyrillic(text)]
    found += [
        _finding("src/vitryny/settings/start.py LEVERS", lever.code, lever.label)
        for lever in LEVERS
        if cyrillic(lever.label)
    ]
    if _LANG not in frame.document(""):
        found.append(f"src/vitryny/pages/frame.py document: немає {_LANG}")
    return found


def database(conn: Connection) -> list[str]:
    """Знахідки в `label` і `phrase` таблиці `code` і в `label` таблиць `topic` і `lever` спільної бази."""
    found: list[str] = []
    for code, label, phrase in conn.execute("SELECT code, label, phrase FROM code ORDER BY code").fetchall():
        for field, value in (("label", label), ("phrase", phrase)):
            if isinstance(value, str) and cyrillic(value):
                found.append(_finding("база code", f"{code} {field}", value))
    for table in ("topic", "lever"):
        for code, label in conn.execute(f"SELECT code, label FROM {table} ORDER BY code").fetchall():
            if isinstance(label, str) and cyrillic(label):
                found.append(_finding(f"база {table}", f"{code} label", label))
    return found
