"""Відмова входу (`auth/authorize.py`, `auth/cimd.py`): код OAuth, а з адресою програми — ще й перехід."""

from dataclasses import dataclass

from vitryny.out.texts import Fixed
from vitryny.out.values import Echo


@dataclass(frozen=True)
class Refusal:
    """Відмова: код OAuth (`Fixed`); з `redirect` — 302 на адресу програми з `error` і `state`, без — сторінка з кодом."""

    error: Fixed
    redirect: Echo | None = None
    state: Echo | None = None
