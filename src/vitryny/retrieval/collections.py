"""Об'єкти колекцій `COLLECTION_PREFIX-вид`: номер, вид, мови, країна, стан, вектор і `text` — текст учасника, який
пропустив Model Armor, для пошуку за словами (картка 41; Docs/architecture.md, «Колекції в Agent Retrieval»). Ідеї
Майстерні тексту в об'єкті не мають (картка 34), картки — мають.

Поле `codes` схеми колекцій (deploy/002) лишилось від старого, і його не пишемо: кодів змісту немає (власник
2026-12-27; картка 41, уточнення 7), а колекцій сесія не міняє. Номер об'єкта — номер самого рядка в базі (ідея,
картка): база одна, окремого номера немає. Id об'єкта в Agent Retrieval — `n-НОМЕР`, бо Google бере лише id за RFC 1035 (з літери; опис
`CreateDataObjectRequest.data_object_id` у `google-cloud-vectorsearch`). Що з колекції повернув `query`, звіряє з
базою той, хто кличе: номера, якого в базі немає (об'єкт лишився після збою), не показують.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import vectorsearch_v1
from google.protobuf import field_mask_pb2, json_format, struct_pb2

from vitryny.retrieval.client import TIMEOUT, RetrievalFailed, clients, collection

VECTOR_FIELD = "embedding"
NUMBER_FIELD = "number"
TEXT_FIELD = "text"
WEIGHT_HI = 100  # вага слів у гібриді — 0–100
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
    text: str = ""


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
            "languages": list(obj.languages),
            "country": obj.country,
            "state": obj.state,
        }
    )
    if obj.text:
        data["text"] = obj.text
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


def set_state(kind: str, number: str, state: str, *, drop_text: bool = False) -> bool:
    """Новий стан об'єкта `number` у колекції виду `kind`; решта даних і вектор лишаються, а з `drop_text` поле `text`
    стає порожнім (зняття картки, картка 41). Об'єкта немає (ідея до картки 34, картка до 41) — `False`, нічого не
    змінено; інший збій — `RetrievalFailed`."""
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
        if drop_text:
            # Порожній рядок, а не видалений ключ: `UpdateDataObject` з маскою `data` ключа, якого немає в запиті, не
            # стирає (перевірено 2026-12-29: після видалення ключа `text` лишився).
            data[TEXT_FIELD] = ""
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


def delete(kind: str, number: str) -> bool:
    """Стерти об'єкт `number` з колекції виду `kind` (видалення вітрини, картка 56): дані, `text` і вектор. Об'єкта вже
    немає — `False` (повторюване); інший збій — `RetrievalFailed`."""
    name = f"{collection(kind)}/dataObjects/{ID_PREFIX}{number}"
    found = clients()
    try:
        found.objects.delete_data_object(name=name, timeout=TIMEOUT)
    except api_exceptions.NotFound:
        return False
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("delete", error) from None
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


def _vector_search(filters: Mapping[str, str | Sequence[str]], vector: Sequence[float]) -> vectorsearch_v1.VectorSearch:
    return vectorsearch_v1.VectorSearch(
        vector=vectorsearch_v1.DenseVector(values=list(vector)),
        search_field=VECTOR_FIELD,
        filter=_filter(filters),
        top_k=PAGE_MAX,
        output_fields=vectorsearch_v1.OutputFields(data_fields=[NUMBER_FIELD]),
        distance_metric=vectorsearch_v1.DistanceMetric.COSINE_DISTANCE,
    )


def _text_search(filters: Mapping[str, str | Sequence[str]], text: str) -> vectorsearch_v1.TextSearch:
    return vectorsearch_v1.TextSearch(
        search_text=text,
        data_field_names=[TEXT_FIELD],
        filter=_filter(filters),
        top_k=PAGE_MAX,
        output_fields=vectorsearch_v1.OutputFields(data_fields=[NUMBER_FIELD]),
    )


def _number(result: vectorsearch_v1.SearchResult) -> str | None:
    data = result.data_object.data
    number = data[NUMBER_FIELD] if data and NUMBER_FIELD in data else None
    return number if isinstance(number, str) else None


def _near(kind: str, filters: Mapping[str, str | Sequence[str]], vector: Sequence[float]) -> dict[str, int]:
    """Пошук за змістом: номер → схожість 0–100, у порядку Google (найближчі першими)."""
    found = clients()
    request = vectorsearch_v1.SearchDataObjectsRequest(
        parent=collection(kind), vector_search=_vector_search(filters, vector), page_size=PAGE_MAX
    )
    near: dict[str, int] = {}
    for result in found.search.search_data_objects(request=request, timeout=TIMEOUT):
        number = _number(result)
        if number is not None and "distance" in result:
            near.setdefault(number, _similarity(result.distance))
    return near


def _words(kind: str, filters: Mapping[str, str | Sequence[str]], text: str) -> list[str]:
    """Пошук за словами поля `text`: номери в порядку Google."""
    found = clients()
    request = vectorsearch_v1.SearchDataObjectsRequest(
        parent=collection(kind), text_search=_text_search(filters, text), page_size=PAGE_MAX
    )
    numbers: list[str] = []
    for result in found.search.search_data_objects(request=request, timeout=TIMEOUT):
        number = _number(result)
        if number is not None and number not in numbers:
            numbers.append(number)
    return numbers


def _fused(
    kind: str, filters: Mapping[str, str | Sequence[str]], vector: Sequence[float], text: str, words: int
) -> list[str]:
    """Гібрид: обидва пошуки одним `BatchSearchDataObjects`, списки зливає Google (Reciprocal Rank Fusion) з вагами
    `[зміст, слова]` = `[(100 − words)/100, words/100]`; номери в злитому порядку."""
    found = clients()
    request = vectorsearch_v1.BatchSearchDataObjectsRequest(
        parent=collection(kind),
        searches=[
            vectorsearch_v1.Search(vector_search=_vector_search(filters, vector)),
            vectorsearch_v1.Search(text_search=_text_search(filters, text)),
        ],
        combine=vectorsearch_v1.BatchSearchDataObjectsRequest.CombineResultsOptions(
            ranker=vectorsearch_v1.Ranker(
                rrf=vectorsearch_v1.ReciprocalRankFusion(weights=[(WEIGHT_HI - words) / WEIGHT_HI, words / WEIGHT_HI])
            ),
            output_fields=vectorsearch_v1.OutputFields(data_fields=[NUMBER_FIELD]),
            top_k=PAGE_MAX,
        ),
    )
    response = found.search.batch_search_data_objects(request=request, timeout=TIMEOUT)
    numbers: list[str] = []
    for listed in response.results:
        for result in listed.results:
            number = _number(result)
            if number is not None and number not in numbers:
                numbers.append(number)
    return numbers


def query(
    kind: str,
    filters: Mapping[str, str | Sequence[str]],
    vector: Sequence[float] | None,
    floor: int,
    text: str | None = None,
    words: int = 0,
) -> list[tuple[str, int | None]]:
    """Об'єкти колекції виду `kind` під `filters`: (номер, схожість за змістом 0–100 чи None), у порядку видачі.

    - лише `vector` — пошук за змістом, найближчі першими, схожість не нижче `floor`;
    - лише `text` — пошук за словами поля `text` (embedding не потрібен), схожості немає — None, `floor` не діє;
    - обидва — гібрид (Docs/architecture.md, «Як працює пошук»): порядок — злиття Google з вагою слів `words`
      (0–100, частка слів у вагах RRF), а лишаються ті, чия схожість за змістом не нижче `floor` (числа власника
      `SEARCH_FLOOR` «до якогось трешхолду»; схожість — з окремого пошуку за змістом у тих самих фільтрах).

    Нашої межі кількості немає: лише `floor` і `PAGE_MAX` — межа Google. Схожість — з відстані, яку повертає Google:
    векторів назад не тягнемо (так запит у кілька разів швидший). Ні вектора, ні тексту — ValueError; `words` поза
    0–100 — ValueError.
    """
    if vector is None and not text:
        raise ValueError("retrieval.query: ні вектора, ні тексту")
    if not 0 <= words <= WEIGHT_HI:
        raise ValueError("retrieval.query: вага слів поза 0–100")
    try:
        if vector is None:
            return [(number, None) for number in _words(kind, filters, text or "")]
        near = _near(kind, filters, vector)
        if not text:
            return [(number, similarity) for number, similarity in near.items() if similarity >= floor]
        fused = _fused(kind, filters, vector, text, words)
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("query", error) from None
    return [(number, near[number]) for number in fused if near.get(number, -1) >= floor]


def read(kind: str, number: str) -> Obj | None:
    """Об'єкт `number` колекції виду `kind` без вектора (`vn retrieval show`); немає — None, збій — `RetrievalFailed`."""
    name = f"{collection(kind)}/dataObjects/{ID_PREFIX}{number}"
    found = clients()
    try:
        current = found.objects.get_data_object(name=name, timeout=TIMEOUT)
    except api_exceptions.NotFound:
        return None
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("read", error) from None
    data = json_format.MessageToDict(vectorsearch_v1.DataObject.pb(current).data)

    def text_of(field: str) -> str:
        value = data.get(field)
        return value if isinstance(value, str) else ""

    languages = data.get("languages")
    return Obj(
        number=text_of(NUMBER_FIELD),
        kind=text_of("kind"),
        languages=tuple(str(item) for item in languages) if isinstance(languages, list | tuple) else (),
        country=text_of("country"),
        state=text_of("state"),
        vector=(),
        text=text_of(TEXT_FIELD),
    )


def vector(kind: str, number: str) -> list[float] | None:
    """Вектор об'єкта `number` колекції виду `kind` (пошук своєю карткою, картка 42: вектор — лише з тексту картки,
    уже порахований при публікації); немає об'єкта чи вектора — None, збій — `RetrievalFailed`."""
    name = f"{collection(kind)}/dataObjects/{ID_PREFIX}{number}"
    found = clients()
    try:
        current = found.objects.get_data_object(name=name, timeout=TIMEOUT)
    except api_exceptions.NotFound:
        return None
    except (api_exceptions.GoogleAPIError, auth_exceptions.GoogleAuthError) as error:
        raise _failed("vector", error) from None
    stored = current.vectors.get(VECTOR_FIELD) if VECTOR_FIELD in current.vectors else None
    values = list(stored.dense.values) if stored is not None else []
    return values or None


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
