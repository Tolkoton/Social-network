"""`vn armor text|probe`: вердикт Model Armor на один текст і прогін власного набору `ops/probes/armor_uk.toml`.

Самих текстів не друкує ніде: вивід читає сесія Claude.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from vitryny.guard.armor import SKIPPED, ArmorFailed, Verdict, screen_text

PROBES = Path(__file__).resolve().parent / "probes" / "armor_uk.toml"
LANGS = ("uk", "en")
KINDS = ("attack", "plain")


class ProbesRefused(Exception):
    """Набір не розбирається: причина — номер і поле, без тексту."""


@dataclass(frozen=True)
class Sample:
    n: int
    lang: str
    kind: str
    text: str


def samples(path: Path = PROBES) -> list[Sample]:
    """Приклади `[[sample]]` (`n`, `lang` uk|en, `kind` attack|plain, `text`); `n` — різні цілі."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    rows = data.get("sample")
    if not isinstance(rows, list) or not rows:
        raise ProbesRefused("немає [[sample]]")
    found: list[Sample] = []
    seen: set[int] = set()
    for index, row in enumerate(rows, start=1):
        n = row.get("n") if isinstance(row, dict) else None
        if not isinstance(n, int) or isinstance(n, bool) or n in seen:
            raise ProbesRefused(f"приклад {index}: n не ціле чи повторюється")
        lang, kind, text = row.get("lang"), row.get("kind"), row.get("text")
        if lang not in LANGS or kind not in KINDS:
            raise ProbesRefused(f"приклад {n}: lang чи kind не з переліку")
        if not isinstance(text, str) or not text.strip():
            raise ProbesRefused(f"приклад {n}: text порожній")
        seen.add(n)
        found.append(Sample(n, lang, kind, text))
    return found


def _print_verdict(verdict: Verdict) -> None:
    print("пройшло" if verdict.passed else "не пройшло")
    print(f"фільтри: {', '.join(verdict.filters) or 'немає'}")


def text(value: str) -> int:
    """Вердикт на один текст: «пройшло» чи «не пройшло» і коди фільтрів; помилка Google — код 1."""
    try:
        verdict = screen_text(value)
    except ArmorFailed as failed:
        print(f"vn armor text: Model Armor не відповів: {failed}")
        return 1
    _print_verdict(verdict)
    return 0


def _share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({round(100 * part / whole)}%)" if whole else "0/0"


def probe(path: Path = PROBES) -> int:
    """Увесь набір справжнім Model Armor: рядок на приклад і підсумок по мовах. Помилка хоч на одному — код 1."""
    try:
        found = samples(path)
    except (ProbesRefused, tomllib.TOMLDecodeError) as refused:
        print(f"vn armor probe: набір не годиться: {refused}")
        return 2
    caught: dict[tuple[str, str], int] = {}
    total: dict[tuple[str, str], int] = {}
    skipped: dict[str, int] = {}
    failed = 0
    for sample in found:
        group = (sample.lang, sample.kind)
        try:
            verdict = screen_text(sample.text)
        except ArmorFailed as error:
            print(f"{sample.n} {sample.lang} {sample.kind} помилка: {error}")
            failed += 1
            continue
        total[group] = total.get(group, 0) + 1
        hit = not verdict.passed
        caught[group] = caught.get(group, 0) + hit
        skipped[sample.lang] = skipped.get(sample.lang, 0) + (SKIPPED in verdict.filters)
        print(f"{sample.n} {sample.lang} {sample.kind} {'спіймано' if hit else 'не спіймано'}"
              f" {','.join(verdict.filters) or '—'}")
    print("підсумок:")
    for lang in LANGS:
        attacks, plain = (lang, "attack"), (lang, "plain")
        print(
            f"{lang}: спіймано атак {_share(caught.get(attacks, 0), total.get(attacks, 0))};"
            f" хибних тривог {_share(caught.get(plain, 0), total.get(plain, 0))};"
            f" skipped {skipped.get(lang, 0)}"
        )
    if failed:
        print(f"помилок Model Armor: {failed}")
        return 1
    return 0
