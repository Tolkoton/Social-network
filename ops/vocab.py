"""`vn vocab load|show|build` і завантаження словника після `vn db migrate` (Docs/conventions.md, «`vn`»).

Файли `src/vitryny/vocab/data/*.toml`: таблиця TOML — група, у ній `"код" = { label = "…", phrase = "…" }`
(`phrase` — лише коли код іде в речення). Код не перейменовується: ним уже підписані чужі картки, тож код
із бази, якого немає у файлах, — відмова з цим кодом, нічого не записано. Нові коди й нові назви, фрази чи
групи — одна транзакція: версія словника +1, `version` цих рядків, подія `vocab.loaded`.

`build` пише файли мов і країн: коди — з `pycountry`, назви англійською — з `babel` (CLDR, `Locale("en")`), не
вигадані; коду без назви в CLDR у файлі немає. Обидві бібліотеки — лише в групі `dev`: файли лягають у git, далі `vn vocab load`.
"""

import importlib.metadata
import json
import re
import tomllib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import psycopg

from vitryny import vocab
from vitryny.log.append import LOCK, append
from vitryny.log.types import EventType
from vitryny.out.values import Code, Label, Num

Connection = psycopg.Connection[tuple[object, ...]]

_GROUP = re.compile(r"[a-z][a-z0-9_]{0,63}")
_FIELDS = frozenset({"label", "phrase"})


class VocabRefused(Exception):
    """Файли словника не годяться або перейменовують код; нічого не записано."""


@dataclass(frozen=True)
class Entry:
    code: Code
    label: Label
    grp: str
    phrase: Label | None


@dataclass(frozen=True)
class Loaded:
    """Підсумок завантаження: версія словника після нього і скільки кодів нових, змінених і без змін."""

    version: int
    new: int
    changed: int
    same: int

    def lines(self) -> list[str]:
        if not self.new and not self.changed:
            return ["словник: без змін", f"версія словника: {self.version}", f"кодів: {self.same}"]
        return [
            f"версія словника: {self.version}",
            f"нових кодів: {self.new}",
            f"змінених: {self.changed}",
            f"без змін: {self.same}",
        ]


def _text(value: object, where: str) -> Label:
    if not isinstance(value, str):
        raise VocabRefused(f"{where}: не рядок")
    try:
        return Label(value)
    except ValueError:
        raise VocabRefused(f"{where}: порожньо чи з керівним знаком") from None


def read(folder: Path) -> dict[str, Entry]:
    """Усі коди з `folder/*.toml`: код → запис. Будь-що не за правилом — VocabRefused, де саме."""
    if not folder.is_dir():
        raise VocabRefused(f"немає теки {folder}")
    entries: dict[str, Entry] = {}
    files = sorted(folder.glob("*.toml"))
    if not files:
        raise VocabRefused(f"у {folder} немає *.toml")
    for path in files:
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            raise VocabRefused(f"{path.name}: не TOML") from None
        for grp, codes in data.items():
            if _GROUP.fullmatch(grp) is None or not isinstance(codes, dict):
                raise VocabRefused(f"{path.name}: група — таблиця з назвою [a-z][a-z0-9_]")
            if grp in vocab.OWN_LISTS:
                raise VocabRefused(f"{path.name} [{grp}]: це перелік tool vocab, не група словника")
            for name, fields in codes.items():
                try:
                    code = Code(name)
                except ValueError:
                    raise VocabRefused(f"{path.name} [{grp}]: код не [a-z0-9_.-] до 64 знаків") from None
                where = f"{path.name} [{grp}] {code.value}"
                if not isinstance(fields, dict) or "label" not in fields or set(fields) - _FIELDS:
                    raise VocabRefused(f"{where}: лише label і, якщо треба, phrase")
                if code.value in entries:
                    raise VocabRefused(f"{where}: код у словнику вдруге")
                phrase = fields.get("phrase")
                entries[code.value] = Entry(
                    code,
                    _text(fields["label"], f"{where} label"),
                    grp,
                    None if phrase is None else _text(phrase, f"{where} phrase"),
                )
    return entries


def load(conn: Connection, folder: Path = vocab.DATA) -> Loaded:
    """Звіряє файли з таблицею `code` і в одній транзакції пише нове й змінене; нічого нового — без запису.

    Код із бази, якого немає у файлах, — VocabRefused з цим кодом (так виглядає й перейменування).
    """
    entries = read(folder)
    with conn.transaction():
        # Lock журналу — і щоб два завантаження не дали ту саму версію.
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        live = {
            str(row[0]): (row[1], row[2], row[3])
            for row in conn.execute("SELECT code, label, grp, phrase FROM code").fetchall()
        }
        gone = sorted(set(live) - set(entries))
        if gone:
            raise VocabRefused(
                f"коду немає у файлах, а код не перейменовується: {', '.join(gone)}; нічого не записано"
            )
        current = vocab.version(conn)
        new = [entry for code, entry in entries.items() if code not in live]
        changed = [
            entry
            for code, entry in entries.items()
            if code in live
            and live[code] != (entry.label.value, entry.grp, None if entry.phrase is None else entry.phrase.value)
        ]
        if not new and not changed:
            return Loaded(current, 0, 0, len(entries))
        version = current + 1
        for entry in new + changed:
            conn.execute(
                "INSERT INTO code (code, label, grp, phrase, version) VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (code) DO UPDATE SET label = excluded.label, grp = excluded.grp,"
                " phrase = excluded.phrase, version = excluded.version",
                (
                    entry.code.value,
                    entry.label.value,
                    entry.grp,
                    None if entry.phrase is None else entry.phrase.value,
                    version,
                ),
            )
        append(
            conn,
            EventType.VOCAB_LOADED,
            codes=sorted((entry.code for entry in new + changed), key=lambda code: code.value),
            nums={"version": Num(version, 1, vocab.VERSION_HI)},
        )
    return Loaded(version, len(new), len(changed), len(entries) - len(new) - len(changed))


def show(conn: Connection, grp: str) -> list[str]:
    """Рядки `vn vocab show ГРУПА`: код, назва, фраза, версія рядка; спершу версія словника."""
    lines = [f"версія словника: {vocab.version(conn)}"]
    rows = conn.execute("SELECT code, label, phrase, version FROM code WHERE grp = %s ORDER BY code", (grp,)).fetchall()
    if not rows:
        lines.append("у групі кодів немає")
    for code, label, phrase, version in rows:
        lines.append(f"{code} «{label}» фраза: {'немає' if phrase is None else f'«{phrase}»'} версія {version}")
    return lines


# Перелік → (файл, група, коди з pycountry, назви з CLDR для `en`).
type _Source = Callable[[], tuple[Iterable[str], Mapping[str, str]]]


def _langs() -> tuple[Iterable[str], Mapping[str, str]]:
    """Коди ISO 639-1 (`alpha_2` з `pycountry.languages`) і назви мов з `Locale("en").languages`."""
    import pycountry
    from babel import Locale

    codes = [str(lang.alpha_2) for lang in pycountry.languages if hasattr(lang, "alpha_2")]
    return codes, Locale("en").languages


def _countries() -> tuple[Iterable[str], Mapping[str, str]]:
    """Офіційні коди ISO 3166-1 alpha-2 (`pycountry.countries`) і назви з `Locale("en").territories`."""
    import pycountry
    from babel import Locale

    return [str(country.alpha_2) for country in pycountry.countries], Locale("en").territories


BUILDS: dict[str, tuple[str, _Source]] = {"langs": ("langs.toml", _langs), "countries": ("countries.toml", _countries)}


def sources() -> str:
    """Версії `babel`, CLDR і `pycountry`, з яких узято коди й назви."""
    from babel.core import get_cldr_version

    return (
        f"babel {importlib.metadata.version('babel')}, CLDR {get_cldr_version()},"
        f" pycountry {importlib.metadata.version('pycountry')}"
    )


def build(names: Iterable[str], folder: Path = vocab.DATA) -> list[str]:
    """Пише `folder/langs.toml` і чи `folder/countries.toml`; рядки підсумку: файл, скільки кодів, скільки без назви.

    Кожен код — `out.Code`, назва — `out.Label`, інакше VocabRefused і файла не записано.
    """
    made = sources()
    lines = [f"джерела: {made}"]
    for name in names:
        file_name, source = BUILDS[name]
        codes, labels = source()
        rows: list[str] = []
        missing = 0
        for raw in sorted(set(codes)):
            text = labels.get(raw)
            if text is None:
                missing += 1
                continue
            try:
                code = Code(raw)
            except ValueError:
                raise VocabRefused(f"{file_name}: код не out.Code") from None
            label = _text(text, f"{file_name} {code.value} label")
            rows.append(f"{json.dumps(code.value)} = {{ label = {json.dumps(label.value, ensure_ascii=False)} }}")
        header = [
            f"# Створив `vn vocab build {name}` з {made}; руками не правити — зібрати наново.",
            "# Код не перейменовується: ним підписані чужі картки. Змінити можна лише label.",
            "",
            f"[{name}]",
        ]
        (folder / file_name).write_text("\n".join(header + rows) + "\n", encoding="utf-8")
        lines.append(f"{file_name}: кодів {len(rows)}, без назви в CLDR {missing}")
    return lines
