"""Відмова входу (`auth/authorize.py`, `auth/cimd.py`, `auth/flow.py`): код OAuth. Переходу на адресу програми
немає ніколи (RFC 9700, 4.11.2): відмову людина бачить сторінкою 400 (`pages/login.py: refused`)."""

from dataclasses import dataclass

from vitryny.out.texts import Fixed


@dataclass(frozen=True)
class Refusal:
    """Відмова: код OAuth (`Fixed`) — `invalid_client` чи інший; сторінка вибирає слова за ним."""

    error: Fixed
