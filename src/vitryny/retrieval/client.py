"""Єдине місце, де створюються клієнти Agent Retrieval і Gemini Embedding (облікові дані — `base/google.py`)."""

from dataclasses import dataclass
from functools import cache

from google import genai
from google.auth import exceptions as auth_exceptions
from google.cloud import vectorsearch_v1

from vitryny.base import config
from vitryny.base import google as base_google

LOCATION = config.REGION
TIMEOUT = 30.0
# Шість колекцій Agent Retrieval: COLLECTION_PREFIX-вид (Docs/architecture.md, «Колекції в Agent Retrieval»).
KINDS = ("workshop", "skill", "need", "interest", "dating", "custom")


class RetrievalFailed(Exception):
    """Agent Retrieval чи модель векторів не відповіли чи відмовили; причина — клас помилки й код Google, без даних."""


@dataclass(frozen=True)
class Clients:
    objects: vectorsearch_v1.DataObjectServiceClient
    search: vectorsearch_v1.DataObjectSearchServiceClient
    project: str
    prefix: str


@cache
def clients() -> Clients:
    """Клієнти об'єктів і пошуку Agent Retrieval, один раз на процес."""
    settings = config.load()
    if not settings.gcp_project or not settings.collection_prefix:
        raise RetrievalFailed("GCP_PROJECT чи COLLECTION_PREFIX порожні")
    try:
        creds = base_google.credentials(settings)
    except auth_exceptions.GoogleAuthError as error:
        raise RetrievalFailed(type(error).__name__) from None
    return Clients(
        objects=vectorsearch_v1.DataObjectServiceClient(credentials=creds),
        search=vectorsearch_v1.DataObjectSearchServiceClient(credentials=creds),
        project=settings.gcp_project,
        prefix=settings.collection_prefix,
    )


def collection(kind: str) -> str:
    """Повна назва колекції виду `kind`; вид не з шести — ValueError."""
    if kind not in KINDS:
        raise ValueError("retrieval: невідомий вид колекції")
    found = clients()
    return f"projects/{found.project}/locations/{LOCATION}/collections/{found.prefix}-{kind}"


@dataclass(frozen=True)
class Model:
    client: genai.Client
    name: str
    dim: int


@cache
def model() -> Model:
    """Клієнт Vertex AI (`google-genai`) у europe-west3 і модель `EMBEDDING_MODEL` розміру `EMBEDDING_DIM`."""
    settings = config.load()
    if not settings.gcp_project or not settings.embedding_model or settings.embedding_dim is None:
        raise RetrievalFailed("GCP_PROJECT, EMBEDDING_MODEL чи EMBEDDING_DIM порожні")
    try:
        creds = base_google.credentials(settings)
    except auth_exceptions.GoogleAuthError as error:
        raise RetrievalFailed(type(error).__name__) from None
    client = genai.Client(vertexai=True, project=settings.gcp_project, location=LOCATION, credentials=creds)
    return Model(client=client, name=settings.embedding_model, dim=settings.embedding_dim)
