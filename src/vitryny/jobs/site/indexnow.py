"""IndexNow (картка 67): поштовх пошуковикам, що сторінки сайту з'явились, змінились чи зникли.

Прочитано 2026-12-27: https://www.indexnow.org/documentation — файл ключа в корені сайту (`/КЛЮЧ.txt`, у ньому сам
ключ; складає `render.py: service`), до 10 000 адрес в одному POST, 200 і 202 — прийнято.

`ping(urls) -> Num | Fixed` — лише коли є `SITE_INDEX` і `INDEXNOW_KEY` (інакше `site.indexnow.off`; адрес немає —
`site.indexnow.idle`): `POST https://api.indexnow.org/indexnow`, `Content-Type: application/json; charset=utf-8`,
`{"host", "key", "keyLocation": SITE_URL/КЛЮЧ.txt, "urlList"}` по `BATCH` адрес. Підсумок — код першої відповіді, що
не 200 і не 202, інакше — код останньої; не дійшло — `site.indexnow.failed`. Збій не повторюється: стан випуску
сайту від нього не залежить (`run.py`).
"""

import json
from collections.abc import Sequence
from urllib.parse import urlsplit

import httpx

from vitryny.base import config
from vitryny.out.texts import Fixed
from vitryny.out.values import Num, SiteLink

ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH = 10_000  # IndexNow: «up to 10,000 URLs per post»
TIMEOUT = 30.0
ACCEPTED = frozenset({200, 202})
CODE_LO, CODE_HI = 100, 599
CONTENT_TYPE = "application/json; charset=utf-8"


def key_path(key: str) -> str:
    """Шлях файла ключа в корені сайту."""
    return f"/{key}.txt"


def ping(urls: Sequence[SiteLink]) -> Num | Fixed:
    """Поштовх IndexNow з адресами `urls` (див. опис модуля)."""
    settings = config.load()
    if not settings.site_index or not settings.indexnow_key or not settings.site_url:
        return Fixed("site.indexnow.off")
    listed = sorted({link.url for link in urls})
    if not listed:
        return Fixed("site.indexnow.idle")
    host = urlsplit(settings.site_url).hostname or ""
    location = SiteLink(key_path(settings.indexnow_key)).url
    last: int | None = None
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            for start in range(0, len(listed), BATCH):
                body = {
                    "host": host,
                    "key": settings.indexnow_key,
                    "keyLocation": location,
                    "urlList": listed[start : start + BATCH],
                }
                response = client.post(
                    ENDPOINT,
                    content=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": CONTENT_TYPE},
                )
                last = response.status_code
                if last not in ACCEPTED:
                    break
    except httpx.HTTPError:
        return Fixed("site.indexnow.failed")
    if last is None or not CODE_LO <= last <= CODE_HI:
        return Fixed("site.indexnow.failed")
    return Num(last, CODE_LO, CODE_HI)
