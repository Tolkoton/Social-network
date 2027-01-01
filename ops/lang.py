"""`vn lang`: чи немає кирилиці в тому, що сервер віддає людям і agents (Docs/conventions.md, «Правила»).

Джерела: значення `WORDS` (`pages/words.py`) і `TEXTS` (`out/texts.py`); `label` і `phrase` кожного коду
`src/vitryny/vocab/data/*.toml` (через `ops/vocab.py: read` — коментарі TOML не беруться); текст
`pages/static/*.js` і `*.css` поза коментарями (у JS — без `/* … */` і без усього від `//` до кінця рядка, також
після коду; у CSS — без `/* … */`); мова документа `pages/frame.py: document` — `<html lang="en">`; `label` і
`phrase` у таблиці `code` спільної бази; назви тем `settings/start.py: TOPICS` і `label` у таблиці `topic` бази
(важелів немає з картки 73: таблиця `lever` — історія, її ніхто не віддає). Відкритий сайт (картка 65): значення
`WORDS` `jobs/site/words.py`, текст `jobs/site/static/*.css` поза коментарями і `<html lang="en">` у
`jobs/site/frame.py: document`. Запис у MCP Registry (картка 71): рядки `deploy/registry/server.json` — ключі й
значення на будь-якій глибині (його читають люди й програми поза нами). Кирилиця — знак, чия назва Unicode починається з CYRILLIC. Нове джерело
тексту для сервера — дописати сюди.
"""

import json
import re
import unicodedata
from pathlib import Path

import psycopg

from ops import vocab
from vitryny.jobs.site import frame as site_frame
from vitryny.jobs.site.words import WORDS as SITE_WORDS
from vitryny.out.texts import TEXTS
from vitryny.pages import frame
from vitryny.pages.words import WORDS
from vitryny.settings.start import TOPICS
from vitryny.vocab import DATA

Connection = psycopg.Connection[tuple[object, ...]]

_ROOT = Path(__file__).resolve().parent.parent
_STATIC = _ROOT / "src" / "vitryny" / "pages" / "static"
_SITE_STATIC = _ROOT / "src" / "vitryny" / "jobs" / "site" / "static"
_REGISTRY = _ROOT / "deploy" / "registry" / "server.json"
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


def _strings(value: object, where: str) -> list[tuple[str, str]]:
    """Усі рядки JSON (ключі й значення) з місцем: `ключ.ключ[номер]`."""
    if isinstance(value, str):
        return [(where, value)]
    if isinstance(value, dict):
        found: list[tuple[str, str]] = []
        for key, item in value.items():
            place = f"{where}.{key}" if where else str(key)
            found += [(place, str(key)), *_strings(item, place)]
        return found
    if isinstance(value, list):
        return [pair for number, item in enumerate(value) for pair in _strings(item, f"{where}[{number}]")]
    return []


def files() -> list[str]:
    """Знахідки в коді й файлах словника; порожньо — кирилиці немає."""
    found: list[str] = []
    found += [_finding("src/vitryny/pages/words.py", key, text) for key, text in WORDS.items() if cyrillic(text)]
    found += [_finding("src/vitryny/out/texts.py", key, text) for key, text in TEXTS.items() if cyrillic(text)]
    found += [
        _finding("src/vitryny/jobs/site/words.py", key, text) for key, text in SITE_WORDS.items() if cyrillic(text)
    ]
    for code, entry in vocab.read(DATA).items():
        for field, value in (("label", entry.label), ("phrase", entry.phrase)):
            if value is not None and cyrillic(value.value):
                found.append(_finding(f"vocab/data [{entry.grp}]", f"{code} {field}", value.value))
    for path in sorted([*_STATIC.glob("*.js"), *_STATIC.glob("*.css"), *_SITE_STATIC.glob("*.css")]):
        for number, line in _code_lines(path):
            if cyrillic(line):
                found.append(_finding(str(path.relative_to(_ROOT)), f"рядок {number}", line))
    found += [_finding("src/vitryny/settings/start.py TOPICS", code, text) for code, text in TOPICS.items() if cyrillic(text)]
    registry = str(_REGISTRY.relative_to(_ROOT))
    for key, text in _strings(json.loads(_REGISTRY.read_text(encoding="utf-8")), ""):
        if cyrillic(text):
            found.append(_finding(registry, key, text))
    if _LANG not in frame.document(""):
        found.append(f"src/vitryny/pages/frame.py document: немає {_LANG}")
    if _LANG not in site_frame.document("", "", index=False):
        found.append(f"src/vitryny/jobs/site/frame.py document: немає {_LANG}")
    return found


def database(conn: Connection) -> list[str]:
    """Знахідки в `label` і `phrase` таблиці `code` і в `label` таблиці `topic` спільної бази."""
    found: list[str] = []
    for code, label, phrase in conn.execute("SELECT code, label, phrase FROM code ORDER BY code").fetchall():
        for field, value in (("label", label), ("phrase", phrase)):
            if isinstance(value, str) and cyrillic(value):
                found.append(_finding("база code", f"{code} {field}", value))
    for code, label in conn.execute("SELECT code, label FROM topic ORDER BY code").fetchall():
        if isinstance(label, str) and cyrillic(label):
            found.append(_finding("база topic", f"{code} label", label))
    return found
