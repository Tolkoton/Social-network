"""Об'єкти колекцій `COLLECTION_PREFIX-вид`: номер, вид, мови, країна, стан і вектор, без тексту людини.

Поле `codes` схеми колекцій (deploy/002) лишається порожнім списком: кодів змісту немає (власник 2026-12-27), а
колекцій сесія не міняє. Номер об'єкта — номер самого рядка в базі (ідея, вітрина): база одна, окремого номера
немає. Id об'єкта в Agent Retrieval — `n-НОМЕР`, бо Google бере лише id за RFC 1035 (з літери; опис
`CreateDataObjectRequest.data_object_id` у `google-cloud-vectorsearch`). Що з колекції повернув `query`, звіряє з
базою той, хто кличе: номера, якого в базі немає (об'єкт лишився після збою), не показують.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import vectorsearch_v1
from google.protobuf import field_mask_pb2, struct_pb2

from vitryny.retrieval.client import TIMEOUT, RetrievalFailed, clients, collection

VECTOR_FIELD = "embedding"
ID_PREFIX = "n-"
# Межа Google: «The maximum value is 1000; values above 1000 will be coerced to 1000» — опис
# `SearchDataObjectsRequest.page_size` (https://docs.cloud.google.com/vector-search/docs/reference/rest/v1/
# projects.locations.collections.dataObjects/search).
PAGE_MAX = 1000


@dataclass(frozen=True)
class Obj:
    number: str
    kind: str
    languages: tuple[str, ...]
    country: str
    state: str
    vector: Sequence[float]


def _failed(what: str, error: Exception) -> RetrievalFailed:
    code = getattr(error, "code", None)
    suffix = "" if code is None or isinstance(error, auth_exceptions.GoogleAuthError) else f" {int(code)}"
    return RetrievalFailed(f"{what} {type(error).__name__}{suffix}")


def _data(obj: Obj) -> struct_pb2.Struct:
    data = struct_pb2.Struct()
    data.update(
        {
            "number": obj.number,
            "kind": obj.kind,
            "codes": [],
            "languages": list(obj.languages),
            "country": obj.country,
            "state": obj.state,
        }
    )
    return data


def upsert(kind: str, obj: Obj) -> None:
    """Об'єкт `obj` у колекцію виду `kind` під id `n-НОМЕР`; уже є — замінити цілим (дані й вектор)."""
    parent = collection(kind)
    found = clients()
    data_object = vectorsearch_v1.DataObject(
        data=_data(obj),
        vectors={VECTOR_FIELD: vectorsearch_v1.Vector(dense=vectorsearch_v1.DenseVector(values=list(obj.vector)))},
    )
    try:
        try:
            found.objects.create_data_object(
                request=vectorsearch_v1.CreateDataObjectRequest(
                    parent=parent, data_object_id=ID_PREFIX + obj.number, data_object=data_object
                ),
                timeout=TIMEOUT,
            )
        except api_exceptions.AlreadyExists:
            data_object.name = f"{parent}/dataObjects/{ID_PREFIX}{obj.number}"
            found.objects.update_data_object(
                request=vectorsearch_v1.UpdateDataObjectRequest(data_object=data_object), timeout=TIMEOUT
            )
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("upsert", error) from None


def set_state(kind: str, number: str, state: str) -> bool:
    """Новий стан об'єкта `number` у колекції виду `kind`; решта даних і вектор лишаються. Об'єкта немає (ідея до
    картки 34) — `False`, нічого не змінено; інший збій — `RetrievalFailed`."""
    name = f"{collection(kind)}/dataObjects/{ID_PREFIX}{number}"
    found = clients()
    try:
        current = found.objects.get_data_object(name=name, timeout=TIMEOUT)
    except api_exceptions.NotFound:
        return False
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("set_state", error) from None
    try:
        data = struct_pb2.Struct()
        data.CopyFrom(vectorsearch_v1.DataObject.pb(current).data)
        data["state"] = state
        found.objects.update_data_object(
            request=vectorsearch_v1.UpdateDataObjectRequest(
                data_object=vectorsearch_v1.DataObject(name=name, data=data),
                update_mask=field_mask_pb2.FieldMask(paths=["data"]),
            ),
            timeout=TIMEOUT,
        )
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("set_state", error) from None
    return True


def _filter(filters: Mapping[str, str | Sequence[str]]) -> struct_pb2.Struct:
    """Фільтри — вид, мова, країна, строк, стан. Рядок — `$eq`, перелік — `$in`; кілька полів — `$and`;
    порожньо — усі об'єкти."""
    parts: list[struct_pb2.Struct] = []
    for field, value in sorted(filters.items()):
        part = struct_pb2.Struct()
        if isinstance(value, str):
            part.update({field: {"$eq": value}})
        else:
            part.update({field: {"$in": list(value)}})
        parts.append(part)
    result = struct_pb2.Struct()
    if len(parts) == 1:
        result.CopyFrom(parts[0])
    elif parts:
        result.update({"$and": parts})
    return result


def _similarity(distance: float) -> int:
    """Косинусна відстань Google (`COSINE_DISTANCE` = 1 − косинус), переведена в ціле 0–100 (від'ємний косинус — 0)."""
    return max(0, min(100, round((1 - distance) * 100)))


def query(
    kind: str, filters: Mapping[str, str | Sequence[str]], vector: Sequence[float], floor: int
) -> list[tuple[str, int]]:
    """Об'єкти колекції виду `kind` під `filters` зі схожістю не нижче `floor`, найближчі першими: (номер, 0–100).

    Нашої межі кількості немає: лише `floor` (власник: «до якогось трешхолду») і `PAGE_MAX` — межа Google.
    Схожість — з відстані, яку повертає Google: векторів назад не тягнемо (так запит у кілька разів швидший).
    """
    found = clients()
    request = vectorsearch_v1.SearchDataObjectsRequest(
        parent=collection(kind),
        vector_search=vectorsearch_v1.VectorSearch(
            vector=vectorsearch_v1.DenseVector(values=list(vector)),
            search_field=VECTOR_FIELD,
            filter=_filter(filters),
            top_k=PAGE_MAX,
            output_fields=vectorsearch_v1.OutputFields(data_fields=["number"]),
            distance_metric=vectorsearch_v1.DistanceMetric.COSINE_DISTANCE,
        ),
        page_size=PAGE_MAX,
    )
    near: list[tuple[str, int]] = []
    try:
        for result in found.search.search_data_objects(request=request, timeout=TIMEOUT):
            data_object = result.data_object
            data = data_object.data
            number = data["number"] if data and "number" in data else None
            if not isinstance(number, str) or "distance" not in result:
                continue
            similarity = _similarity(result.distance)
            if similarity < floor:
                break
            near.append((number, similarity))
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("query", error) from None
    return near


def count(kind: str) -> int:
    """Скільки об'єктів у колекції виду `kind` (Agent Retrieval, COUNT без фільтра)."""
    found = clients()
    try:
        response = found.search.aggregate_data_objects(
            request=vectorsearch_v1.AggregateDataObjectsRequest(
                parent=collection(kind), aggregate=vectorsearch_v1.AggregationMethod.COUNT
            ),
            timeout=TIMEOUT,
        )
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("count", error) from None
    for result in response.aggregate_results:
        for value in result.values():
            if isinstance(value, int | float) and not isinstance(value, bool):
                return int(value)
    raise RetrievalFailed("count: Google не повернув числа")
