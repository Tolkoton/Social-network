"""Середовище сервера: читає лише змінні середовища, нічого не вигадує й не підставляє."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

REGION = "europe-west3"
ARMOR_IMAGE_LOCATION = "eu"

_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
_PORT = r"[1-9][0-9]{0,4}"
_BASE_URL = re.compile(rf"https://{_HOST}|http://(?:localhost|127\.0\.0\.1):{_PORT}")
# Назва сайту Firebase Hosting (картка 65): малі латинські, цифри й `-`, до 30 знаків.
_SITE_ID = re.compile(r"[a-z0-9-]{1,30}")
SITE_INDEX_ON = "1"
# Ключ IndexNow (https://www.indexnow.org/documentation): «a-z, A-Z, 0-9, and dashes», 8–128 знаків.
_INDEXNOW_KEY = re.compile(r"[a-zA-Z0-9-]{8,128}")
# Service account Cloud Scheduler (картка 47): адреса service account проєкту Google.
# ID програм у сервісах підключених акаунтів (картка 74): GitHub, LinkedIn, Meta, Instagram; з карткою 84 — Google.
_PROVIDER_IDS = ("GOOGLE_CLIENT_ID", "GITHUB_CLIENT_ID", "LINKEDIN_CLIENT_ID", "META_APP_ID", "INSTAGRAM_APP_ID")
_PROVIDER_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")
_SCHEDULER_SA = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com")


class ConfigRefused(ValueError):
    """Середовище не годиться. Причина називає змінну й правило, але не значення."""


@dataclass(frozen=True)
class Settings:
    base_url: str
    database_url: str
    region: str
    armor_image_location: str
    gcp_project: str
    cloudsql_instance: str
    db_name: str
    db_iam_user: str
    quarantine_bucket: str
    originals_bucket: str
    armor_template: str
    collection_prefix: str
    embedding_model: str
    embedding_dim: int | None
    impersonate_sa: str
    # rp id WebAuthn (картка 22): порожньо — хост BASE_URL; інакше — сам хост чи його суфікс (passkey на весь домен).
    rp_id: str = ""
    site_id: str = ""
    site_url: str = ""
    site_index: bool = False
    indexnow_key: str = ""
    scheduler_sa: str = ""
    # Підключені акаунти (картка 74): ID програм у сервісах; порожнє — підключення цього сервісу ще не ввімкнено.
    google_client_id: str = ""  # картка 84: вхід через Google
    github_client_id: str = ""
    linkedin_client_id: str = ""
    meta_app_id: str = ""
    instagram_app_id: str = ""


def load(environ: Mapping[str, str] = os.environ) -> Settings:
    """Settings зі змінних BASE_URL, DATABASE_URL, REGION, ARMOR_IMAGE_LOCATION і назв ресурсів Google.

    Назви ресурсів (GCP_PROJECT, CLOUDSQL_INSTANCE, DB_NAME, DB_IAM_USER, QUARANTINE_BUCKET, ORIGINALS_BUCKET,
    ARMOR_TEMPLATE, COLLECTION_PREFIX, EMBEDDING_MODEL, EMBEDDING_DIM, IMPERSONATE_SA), BASE_URL і DATABASE_URL
    порожніми приймає. Відмовляє (ConfigRefused), коли REGION не europe-west3, ARMOR_IMAGE_LOCATION не eu,
    непорожній BASE_URL — не https://ХОСТ і не http://localhost:ПОРТ чи http://127.0.0.1:ПОРТ (без шляху),
    або непорожній EMBEDDING_DIM — не додатне ціле.

    RP_ID (картка 22) — rp id passkey: порожньо — хост BASE_URL (як до картки 22); інакше — сам хост BASE_URL або
    його суфікс після крапки, що й сам має крапку всередині (`connectbyinterests.com` для
    `app.connectbyinterests.com`); ні — ConfigRefused. Origin passkey лишається BASE_URL.

    Сайт (картка 65): SITE_ID — назва сайту Firebase Hosting (`[a-z0-9-]` до 30), SITE_URL — його адреса (правило
    BASE_URL), SITE_INDEX — `1` (сайт іде в пошук) чи порожнє (`noindex` на всьому сайті). Порожні SITE_ID і
    SITE_URL приймає (будівник тоді відмовляє, `card_publish` і `me` — без `page`); не за правилом — ConfigRefused.
    INDEXNOW_KEY (картка 67) — ключ IndexNow (`[a-zA-Z0-9-]` 8–128; не секрет: лежить у корені сайту) чи порожнє
    (IndexNow вимкнено; ставить картка 70); не за правилом — ConfigRefused.
    SCHEDULER_SA (картка 47) — service account Cloud Scheduler, чий OIDC token приймає `POST /jobs/night`
    (`ІМ'Я@ПРОЄКТ.iam.gserviceaccount.com`) чи порожнє (ендпойнт завжди 401); не за правилом — ConfigRefused.
    GITHUB_CLIENT_ID, LINKEDIN_CLIENT_ID, META_APP_ID (Facebook), INSTAGRAM_APP_ID (картка 74) — ID програм у сервісах
    (`[A-Za-z0-9._-]` до 128) чи порожнє (сервісу немає на сторінці `/accounts`, картка 86); не за правилом —
    ConfigRefused. Їхні секрети — `secret`. GOOGLE_CLIENT_ID (картка 84) — те саме правило; порожнє — кнопки
    «Continue with Google» немає.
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
    rp_id = environ.get("RP_ID", "")
    if rp_id and not _valid_rp_id(rp_id, base_url):
        raise ConfigRefused("RP_ID не хост BASE_URL і не його суфікс після крапки з крапкою всередині")
    embedding_dim = environ.get("EMBEDDING_DIM", "")
    if embedding_dim and (not embedding_dim.isascii() or not embedding_dim.isdigit() or int(embedding_dim) < 1):
        raise ConfigRefused("EMBEDDING_DIM не додатне ціле")
    site_id = environ.get("SITE_ID", "")
    if site_id and _SITE_ID.fullmatch(site_id) is None:
        raise ConfigRefused("SITE_ID не [a-z0-9-] до 30 знаків")
    site_url = environ.get("SITE_URL", "")
    if site_url and not _valid_base_url(site_url):
        raise ConfigRefused("SITE_URL не https://ХОСТ і не http://localhost:ПОРТ чи http://127.0.0.1:ПОРТ (без шляху)")
    site_index = environ.get("SITE_INDEX", "")
    if site_index not in ("", SITE_INDEX_ON):
        raise ConfigRefused("SITE_INDEX не 1 і не порожній")
    indexnow_key = environ.get("INDEXNOW_KEY", "")
    if indexnow_key and _INDEXNOW_KEY.fullmatch(indexnow_key) is None:
        raise ConfigRefused("INDEXNOW_KEY не [a-zA-Z0-9-] від 8 до 128 знаків")
    scheduler_sa = environ.get("SCHEDULER_SA", "")
    if scheduler_sa and _SCHEDULER_SA.fullmatch(scheduler_sa) is None:
        raise ConfigRefused("SCHEDULER_SA не ІМ'Я@ПРОЄКТ.iam.gserviceaccount.com")
    providers: dict[str, str] = {}
    for name in _PROVIDER_IDS:
        value = environ.get(name, "")
        if value and _PROVIDER_ID.fullmatch(value) is None:
            raise ConfigRefused(f"{name} не [A-Za-z0-9._-] до 128 знаків")
        providers[name] = value
    return Settings(
        base_url=base_url,
        database_url=database_url,
        region=region,
        armor_image_location=armor_image_location,
        gcp_project=environ.get("GCP_PROJECT", ""),
        cloudsql_instance=environ.get("CLOUDSQL_INSTANCE", ""),
        db_name=environ.get("DB_NAME", ""),
        db_iam_user=environ.get("DB_IAM_USER", ""),
        quarantine_bucket=environ.get("QUARANTINE_BUCKET", ""),
        originals_bucket=environ.get("ORIGINALS_BUCKET", ""),
        armor_template=environ.get("ARMOR_TEMPLATE", ""),
        collection_prefix=environ.get("COLLECTION_PREFIX", ""),
        embedding_model=environ.get("EMBEDDING_MODEL", ""),
        embedding_dim=int(embedding_dim) if embedding_dim else None,
        impersonate_sa=environ.get("IMPERSONATE_SA", ""),
        rp_id=rp_id,
        site_id=site_id,
        site_url=site_url,
        site_index=site_index == SITE_INDEX_ON,
        indexnow_key=indexnow_key,
        scheduler_sa=scheduler_sa,
        google_client_id=providers["GOOGLE_CLIENT_ID"],
        github_client_id=providers["GITHUB_CLIENT_ID"],
        linkedin_client_id=providers["LINKEDIN_CLIENT_ID"],
        meta_app_id=providers["META_APP_ID"],
        instagram_app_id=providers["INSTAGRAM_APP_ID"],
    )


# Підключені акаунти (картка 74): секрети програм у сервісах і LINK_KEY — ключ HMAC, яким номер акаунта стає `key`.
_SECRETS = frozenset(
    {
        "SIGNING_KEY",
        "GOOGLE_CLIENT_SECRET",
        "GITHUB_CLIENT_SECRET",
        "LINKEDIN_CLIENT_SECRET",
        "META_APP_SECRET",
        "INSTAGRAM_APP_SECRET",
        "LINK_KEY",
    }
)


def secret(name: str, environ: Mapping[str, str] = os.environ) -> str:
    """Значення секрету зі змінної середовища (на Cloud Run її ставить Secret Manager, локально — `vn`).

    Лише назви з переліку (SIGNING_KEY; з карткою 74 — GITHUB_CLIENT_SECRET, LINKEDIN_CLIENT_SECRET, META_APP_SECRET,
    INSTAGRAM_APP_SECRET, LINK_KEY; з карткою 84 — GOOGLE_CLIENT_SECRET); невідома назва чи порожнє значення — ConfigRefused без значення.
    У Settings секрета немає, тож `vn about` його не друкує.
    """
    if name not in _SECRETS:
        raise ConfigRefused("секрет не з переліку")
    value = environ.get(name, "")
    if not value:
        raise ConfigRefused(f"{name} порожній")
    return value


def _valid_base_url(value: str) -> bool:
    match = _BASE_URL.fullmatch(value)
    if match is None:
        return False
    if value.startswith("http://"):
        return 1 <= int(value.rsplit(":", 1)[1]) <= 65535
    return True


def _valid_rp_id(value: str, base_url: str) -> bool:
    """RP_ID — хост BASE_URL чи його суфікс після крапки з крапкою всередині; порожній BASE_URL — ні."""
    host = urlsplit(base_url).hostname if base_url else None
    if not host or re.fullmatch(_HOST, value) is None:
        return False
    rp_id = value.lower()
    return rp_id == host or ("." in rp_id and host.endswith("." + rp_id))
