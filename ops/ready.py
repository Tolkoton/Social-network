"""`vn about --ready`: чи є в проєкті Google все, що назвав профіль. До Google — лише як vitryny-ops."""

import json
from collections.abc import Callable, Mapping

import httpx
from google import genai
from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.auth.credentials import Credentials
from google.auth.transport.requests import Request
from google.cloud import modelarmor_v1, secretmanager_v1, vectorsearch_v1

from vitryny.base import google as base_google
from vitryny.base.config import Settings

COLLECTION_KINDS = ("workshop", "skill", "need", "interest", "dating", "custom")
PLAIN_WORD = "вітрина"
TIMEOUT = 30.0
# Чим відмовляє Google (і сам перелік — RuntimeError): gRPC і REST клієнтів, облікові дані, genai, HTTP.
GOOGLE_ERRORS = (
    api_exceptions.GoogleAPIError,
    auth_exceptions.GoogleAuthError,
    genai.errors.APIError,
    httpx.HTTPError,
    RuntimeError,
)


def collections(settings: Settings) -> list[str]:
    """Назви шести колекцій Agent Retrieval: ПРЕФІКС-вид."""
    return [f"{settings.collection_prefix}-{kind}" for kind in COLLECTION_KINDS]


class NotOps(Exception):
    """Token vitryny-ops не взято; причина — від Google."""


def reason(error: BaseException) -> str:
    """Причина від Google одним рядком; тіло помилки REST у аргументах (як у google-auth) — «КОД СТАН: повідомлення»."""
    text = ""
    for arg in error.args:
        if isinstance(arg, str) and arg.lstrip().startswith("{"):
            try:
                body = json.loads(arg).get("error", {})
                text = f"{body.get('code', '')} {body.get('status', '')}: {body.get('message', '')}"
            except (ValueError, AttributeError):
                continue
    text = " ".join((text or str(error)).split()) or type(error).__name__
    return text if len(text) <= 400 else text[:400] + "…"


def ops_credentials(settings: Settings, scopes: tuple[str, ...] = base_google.SCOPES) -> tuple[Credentials, str]:
    """Облікові дані vitryny-ops з областями `scopes` і token до них; не вийшло — NotOps. Інших сервісів не кличе."""
    if not settings.impersonate_sa:
        raise NotOps("у профілі немає [ops] ops_account")
    try:
        creds = base_google.credentials(settings, scopes)
        # refresh у google-auth без анотацій; тип — той, що має насправді.
        refresh: Callable[[Request], None] = creds.refresh
        refresh(Request())
    except GOOGLE_ERRORS as error:
        raise NotOps(reason(error)) from error
    token = creds.token
    if not isinstance(token, str) or not token:
        raise NotOps("Google не дав token")
    return creds, token


def _rest(token: str, url: str, params: Mapping[str, str] | None = None) -> None:
    """GET до REST Google; не 200 — RuntimeError з кодом, станом і повідомленням Google."""
    response = httpx.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT)
    if response.status_code == 200:
        return
    try:
        error = response.json().get("error", {})
        message = f"{error.get('code', response.status_code)} {error.get('status', '')}: {error.get('message', '')}"
    except (ValueError, AttributeError):
        message = f"{response.status_code}"
    raise RuntimeError(message)


def checks(settings: Settings, secrets: Mapping[str, str], creds: Credentials, token: str) -> list[
    tuple[str, Callable[[], str]]
]:
    """Перелік перевірок: (що, виклик). Виклик повертає додаток до «є» (чи порожньо) або кидає причину."""
    project, region = settings.gcp_project, settings.region
    found: list[tuple[str, Callable[[], str]]] = []

    def cloudsql() -> str:
        instance = settings.cloudsql_instance.rsplit(":", 1)[-1]
        if not project or not instance:
            raise RuntimeError("GCP_PROJECT чи CLOUDSQL_INSTANCE порожні")
        _rest(token, f"https://sqladmin.googleapis.com/v1/projects/{project}/instances/{instance}")
        return ""

    found.append((f"Cloud SQL {settings.cloudsql_instance}", cloudsql))

    for bucket in (settings.quarantine_bucket, settings.originals_bucket):

        def objects(bucket: str = bucket) -> str:
            if not bucket:
                raise RuntimeError("назва бакета порожня")
            _rest(token, f"https://storage.googleapis.com/storage/v1/b/{bucket}/o", {"maxResults": "1"})
            return ""

        found.append((f"бакет {bucket or 'без назви'}", objects))

    for location in (region, settings.armor_image_location):

        def armor(location: str = location) -> str:
            if not project or not settings.armor_template:
                raise RuntimeError("GCP_PROJECT чи ARMOR_TEMPLATE порожні")
            client = modelarmor_v1.ModelArmorClient(
                credentials=creds, client_options={"api_endpoint": f"modelarmor.{location}.rep.googleapis.com"}
            )
            client.sanitize_user_prompt(
                request=modelarmor_v1.SanitizeUserPromptRequest(
                    name=f"projects/{project}/locations/{location}/templates/{settings.armor_template}",
                    user_prompt_data=modelarmor_v1.DataItem(text=PLAIN_WORD),
                ),
                timeout=TIMEOUT,
            )
            return ""

        found.append((f"шаблон Model Armor {settings.armor_template} у {location}", armor))

    vector = vectorsearch_v1.VectorSearchServiceClient(credentials=creds)
    for name in collections(settings):

        def collection(name: str = name) -> str:
            if not project or not settings.collection_prefix:
                raise RuntimeError("GCP_PROJECT чи COLLECTION_PREFIX порожні")
            vector.get_collection(name=f"projects/{project}/locations/{region}/collections/{name}", timeout=TIMEOUT)
            return ""

        found.append((f"колекція {name}", collection))

    def model() -> str:
        if not settings.embedding_model:
            raise RuntimeError("EMBEDDING_MODEL порожній")
        client = genai.Client(vertexai=True, project=project, location=region, credentials=creds)
        response = client.models.embed_content(model=settings.embedding_model, contents=PLAIN_WORD)
        values = response.embeddings[0].values if response.embeddings else None
        if not values:
            raise RuntimeError("Google не повернув вектора")
        if settings.embedding_dim is not None and len(values) != settings.embedding_dim:
            raise RuntimeError(f"розмір {len(values)}, а EMBEDDING_DIM {settings.embedding_dim}")
        return f"розмір {len(values)}"

    found.append((f"модель {settings.embedding_model or 'без назви'}", model))

    for variable, secret in secrets.items():

        def readable(secret: str = secret) -> str:
            client = secretmanager_v1.SecretManagerServiceClient(credentials=creds)
            version = client.access_secret_version(
                name=f"projects/{project}/secrets/{secret}/versions/latest", timeout=TIMEOUT
            )
            if not version.payload.data:
                raise RuntimeError("значення порожнє")
            return ""

        found.append((f"секрет {secret} ({variable})", readable))
    return found


def run(settings: Settings, secrets: Mapping[str, str]) -> int:
    """Друкує «є» чи «немає: причина від Google» для кожного ресурсу; код 1, якщо хоч одного немає чи не vitryny-ops."""
    try:
        creds, token = ops_credentials(settings)
    except NotOps as refused:
        print(f"облікові дані не vitryny-ops: {refused}")
        return 1
    print(f"облікові дані: {settings.impersonate_sa}")
    code = 0
    for what, check in checks(settings, secrets, creds, token):
        try:
            extra = check()
        except GOOGLE_ERRORS as error:
            print(f"{what}: немає: {reason(error)}")
            code = 1
        else:
            print(f"{what}: є{', ' + extra if extra else ''}")
    return code
