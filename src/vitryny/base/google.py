"""Облікові дані Google беруться лише тут: інші модулі не кличуть google.auth.default() і impersonation самі."""

from collections.abc import Callable

import google.auth
from google.auth import impersonated_credentials
from google.auth.credentials import Credentials

from vitryny.base.config import Settings

SCOPES = ("https://www.googleapis.com/auth/cloud-platform",)
# Конструктор у google-auth без анотацій; тут він названий з типом, який має насправді.
_impersonated: Callable[..., Credentials] = impersonated_credentials.Credentials


def credentials(settings: Settings, scopes: tuple[str, ...] = SCOPES) -> Credentials:
    """Є IMPERSONATE_SA — його impersonated credentials поверх google.auth.default(); немає — google.auth.default().

    `scopes` — області token (картка 70: Search Console і Site Verification для `vn site console`): з IMPERSONATE_SA
    вони йдуть у `target_scopes`, а джерело лишається з `SCOPES`; без нього — у `google.auth.default(scopes=…)`.
    Token не бере: перший запит (чи refresh) іде до Google. Без IMPERSONATE_SA — шлях Cloud Run,
    де google.auth.default() і є service account сервера.
    """
    if not settings.impersonate_sa:
        source, _ = google.auth.default(scopes=list(scopes))
        return source
    source, _ = google.auth.default(scopes=SCOPES)
    return _impersonated(
        source_credentials=source,
        target_principal=settings.impersonate_sa,
        target_scopes=list(scopes),
    )
