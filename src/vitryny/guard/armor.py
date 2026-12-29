"""Замок 2: текст і малюнок учасника — через Model Armor (`sanitize_user_prompt`, шаблон ARMOR_TEMPLATE).

Текст — у europe-west3 (`config.REGION`). Малюнок (картка 44) — лише через мультирегіональну адресу
`ARMOR_IMAGE_LOCATION` (`eu`; https://docs.cloud.google.com/model-armor/feature-availability-by-region): той самий
запит користувача, у `byte_item` — `IMAGE` і байти файлу (https://docs.cloud.google.com/model-armor/screen-images);
шаблон тієї самої назви в `eu` (deploy/002). Вердикт для обох однаковий і не несе ні вмісту, ні сирої відповіді
Google: лише «пройшло» і коди фільтрів, що спрацювали.
"""

from dataclasses import dataclass
from functools import cache

from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import modelarmor_v1

from vitryny.base import config
from vitryny.base import google as base_google

LOCATION = config.REGION
IMAGE_LOCATION = config.ARMOR_IMAGE_LOCATION
# Формати, які перевіряє Model Armor (screen-images: «JPEG, PNG, and BMP»): mime → перші байти файлу.
IMAGE_TYPES = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/bmp": b"BM",
}
TIMEOUT = 30.0
SKIPPED = "skipped"
# Збіг без жодного фільтра, що його назвав: Google сказав MATCH_FOUND, а котрий фільтр — ні.
UNNAMED = "unnamed"


@dataclass(frozen=True)
class Verdict:
    """Що сказав Model Armor: `passed` і коди фільтрів, що спрацювали (`pi_and_jailbreak`, …, `skipped`)."""

    passed: bool
    filters: tuple[str, ...]


class ArmorFailed(Exception):
    """Model Armor не відповів чи відмовив; причина — клас помилки й код Google, без тексту запиту."""


@cache
def _client(location: str = LOCATION) -> tuple[modelarmor_v1.ModelArmorClient, str]:
    """Один клієнт на процес і адресу (`LOCATION` для тексту, `IMAGE_LOCATION` для малюнка) і повна назва шаблону;
    облікові дані — з `base/google.py`."""
    settings = config.load()
    if not settings.gcp_project or not settings.armor_template:
        raise ArmorFailed("GCP_PROJECT чи ARMOR_TEMPLATE порожні")
    client = modelarmor_v1.ModelArmorClient(
        credentials=base_google.credentials(settings),
        client_options={"api_endpoint": f"modelarmor.{location}.rep.googleapis.com"},
    )
    template = f"projects/{settings.gcp_project}/locations/{location}/templates/{settings.armor_template}"
    return client, template


def _states(result: modelarmor_v1.FilterResult) -> list[tuple[int, int]]:
    """(execution_state, match_state) одного фільтра; SDP несе їх у inspect і deidentify."""
    message = modelarmor_v1.FilterResult.pb(result)
    kind = message.WhichOneof("filter_result")
    if kind is None:
        return []
    inner = getattr(message, kind)
    if kind == "sdp_filter_result":
        part = inner.WhichOneof("result")
        return [] if part is None else [(getattr(inner, part).execution_state, getattr(inner, part).match_state)]
    return [(inner.execution_state, inner.match_state)]


def screen_text(text: str) -> Verdict:
    """Текст учасника — у Model Armor. Фільтр, що не виконався (EXECUTION_SKIPPED), — «не пройшло», код `skipped`.

    Помилка Google чи облікових даних, а також `invocation_result` FAILURE — `ArmorFailed` без тексту.
    """
    return _screen(LOCATION, modelarmor_v1.DataItem(text=text))


def screen_image(data: bytes, mime: str) -> Verdict:
    """Малюнок учасника (JPEG, PNG чи BMP — `IMAGE_TYPES`) — у Model Armor через `IMAGE_LOCATION`. Межу розміру
    (`settings/start.py: ARMOR_MAX_IMAGE_BYTES`) і формат перевіряє той, хто кличе: більший файл Model Armor
    пропускає без перевірки (усі фільтри EXECUTION_SKIPPED — тут «не пройшло», `skipped`). Інший mime — ValueError.

    Вердикт — як для тексту; помилка Google чи `invocation_result` FAILURE — `ArmorFailed` без вмісту.
    """
    if mime not in IMAGE_TYPES:
        raise ValueError("screen_image: не JPEG, PNG чи BMP")
    item = modelarmor_v1.ByteDataItem(byte_data_type=modelarmor_v1.ByteDataItem.ByteItemType.IMAGE, byte_data=data)
    return _screen(IMAGE_LOCATION, modelarmor_v1.DataItem(byte_item=item))


def _screen(location: str, item: modelarmor_v1.DataItem) -> Verdict:
    """Запит користувача `item` у шаблон адреси `location` → `Verdict`."""
    client, template = _client(location)
    try:
        response = client.sanitize_user_prompt(
            request=modelarmor_v1.SanitizeUserPromptRequest(name=template, user_prompt_data=item),
            timeout=TIMEOUT,
        )
    except api_exceptions.GoogleAPIError as error:
        code = getattr(error, "code", None)
        raise ArmorFailed(f"{type(error).__name__} {'' if code is None else int(code)}".rstrip()) from None
    except auth_exceptions.GoogleAuthError as error:
        raise ArmorFailed(type(error).__name__) from None
    result = response.sanitization_result
    if result.invocation_result == modelarmor_v1.InvocationResult.FAILURE:
        raise ArmorFailed("invocation_result FAILURE")
    matched: list[str] = []
    skipped = not result.filter_results
    for name, filtered in sorted(result.filter_results.items()):
        states = _states(filtered)
        if not states:
            skipped = True
        for execution, match in states:
            if execution != modelarmor_v1.FilterExecutionState.EXECUTION_SUCCESS:
                skipped = True
            elif match == modelarmor_v1.FilterMatchState.MATCH_FOUND and name not in matched:
                matched.append(name)
    if result.filter_match_state == modelarmor_v1.FilterMatchState.MATCH_FOUND and not matched:
        matched.append(UNNAMED)
    if skipped:
        matched.append(SKIPPED)
    return Verdict(passed=not matched, filters=tuple(matched))
