"""Середовище сервера: читає лише змінні середовища, нічого не вигадує й не підставляє."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

REGION = "europe-west3"
ARMOR_IMAGE_LOCATION = "eu"

_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
_PORT = r"[1-9][0-9]{0,4}"
_BASE_URL = re.compile(rf"https://{_HOST}|http://(?:localhost|127\.0\.0\.1):{_PORT}")


class ConfigRefused(ValueError):
    """Середовище не годиться. Причина називає змінну й правило, але не значення."""


@dataclass(frozen=True)
class Settings:
    base_url: str
    database_url: str
    region: str
    armor_image_location: str


def load(environ: Mapping[str, str] = os.environ) -> Settings:
    """Settings зі змінних BASE_URL, DATABASE_URL, REGION, ARMOR_IMAGE_LOCATION.

    Порожні BASE_URL і DATABASE_URL приймає. Відмовляє (ConfigRefused), коли REGION не europe-west3,
    ARMOR_IMAGE_LOCATION не eu, або непорожній BASE_URL — не https://ХОСТ і не http://localhost:ПОРТ
    чи http://127.0.0.1:ПОРТ (без шляху).
    """
    base_url = environ.get("BASE_URL", "")
    database_url = environ.get("DATABASE_URL", "")
    region = environ.get("REGION", "")
    armor_image_location = environ.get("ARMOR_IMAGE_LOCATION", "")
    if region != REGION:
        raise ConfigRefused(f"REGION не {REGION}")
    if armor_image_location != ARMOR_IMAGE_LOCATION:
        raise ConfigRefused(f"ARMOR_IMAGE_LOCATION не {ARMOR_IMAGE_LOCATION}")
    if base_url and not _valid_base_url(base_url):
        raise ConfigRefused("BASE_URL не https://ХОСТ і не http://localhost:ПОРТ чи http://127.0.0.1:ПОРТ (без шляху)")
    return Settings(
        base_url=base_url,
        database_url=database_url,
        region=region,
        armor_image_location=armor_image_location,
    )


def _valid_base_url(value: str) -> bool:
    match = _BASE_URL.fullmatch(value)
    if match is None:
        return False
    if value.startswith("http://"):
        return 1 <= int(value.rsplit(":", 1)[1]) <= 65535
    return True
