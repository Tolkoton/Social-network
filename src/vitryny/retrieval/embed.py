"""Вектори: `EMBEDDING_MODEL` у europe-west3, один тип задачі для об'єктів і запитів, розмір `EMBEDDING_DIM`."""

from collections.abc import Sequence

from google.auth import exceptions as auth_exceptions
from google.genai import errors as genai_errors
from google.genai import types

from vitryny.retrieval.client import RetrievalFailed, model

# Той самий тип задачі і для об'єкта колекції, і для запиту: обидва — текст учасника.
TASK_TYPE = "SEMANTIC_SIMILARITY"


def embed(texts: Sequence[str]) -> list[list[float]]:
    """Вектор на кожен текст, у тому самому порядку. Помилка Google чи інший розмір — `RetrievalFailed` без тексту."""
    found = model()
    vectors: list[list[float]] = []
    config = types.EmbedContentConfig(task_type=TASK_TYPE, output_dimensionality=found.dim)
    for text in texts:
        # Один текст на виклик: gemini-embedding-001 на Vertex AI бере один вхід у запиті.
        try:
            response = found.client.models.embed_content(model=found.name, contents=text, config=config)
        except genai_errors.APIError as error:
            raise RetrievalFailed(f"embed {type(error).__name__} {error.code}") from None
        except auth_exceptions.GoogleAuthError as error:
            raise RetrievalFailed(f"embed {type(error).__name__}") from None
        values = response.embeddings[0].values if response.embeddings else None
        if not values or len(values) != found.dim:
            raise RetrievalFailed(f"embed: розмір {len(values or [])}, а EMBEDDING_DIM {found.dim}")
        vectors.append(list(values))
    return vectors
