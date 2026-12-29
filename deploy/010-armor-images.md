# 010 — Model Armor у `eu` перевіряє й малюнки (модальність IMAGE у шаблоні `vitryny-dev`)

**Що зробити.** У шаблоні Model Armor `vitryny-dev` в `eu` (його створив deploy/002, крок (е), саме для малюнків)
увімкнути модальність малюнків: `templateMetadata.modalities` = `MODALITY_TEXT`, `MODALITY_IMAGE`. Без неї шаблон
перевіряє лише текст («If not specified or empty, only text modality», `google.cloud.modelarmor_v1`,
`Template.TemplateMetadata.modalities`), і запит із малюнком (картка 44, `guard/armor.py: screen_image`) дає
`invocationResult: FAILURE`. Решта шаблону — як у deploy/002: фільтри не міняються, multi-language detection лишається.
Шаблон у `europe-west3` (лише текст) не чіпати.

Межі:

- лише шаблон `projects/vitryny-dev-481925/locations/eu/templates/vitryny-dev`; інших шаблонів, фільтрів, прав і
  ресурсів не міняти й не видаляти;
- файлів проєкту (`/home/lao/projects/social-network`) не міняти; `.env` і token не друкувати.

```
P=vitryny-dev-481925
TOKEN() { gcloud auth print-access-token; }
T=https://modelarmor.eu.rep.googleapis.com/v1/projects/$P/locations/eu/templates/vitryny-dev
```

### (а) Як є зараз

```
curl -sS -H "Authorization: Bearer $(TOKEN)" "$T"
```

### (б) Модальності

`updateMask=templateMetadata` замінює весь `templateMetadata`, тому multi-language detection — у тілі знову:

```
cat > /tmp/vitryny-armor-eu.json <<'EOF'
{
  "templateMetadata": {
    "multiLanguageDetection": {"enableMultiLanguageDetection": true},
    "modalities": ["MODALITY_TEXT", "MODALITY_IMAGE"]
  }
}
EOF
curl -sS -X PATCH -H "Authorization: Bearer $(TOKEN)" -H "Content-Type: application/json" \
  "$T?updateMask=templateMetadata" -d @/tmp/vitryny-armor-eu.json
```

### (в) Перевірка

Шаблон після зміни і малюнок PNG 1×1 (сталий, без нічиїх даних):

```
curl -sS -H "Authorization: Bearer $(TOKEN)" "$T"
curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "Content-Type: application/json" "$T:sanitizeUserPrompt" \
  -d '{"userPromptData":{"byteItem":{"byteDataType":"IMAGE","byteData":"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="}}}'
```

## Успіх

- у відповіді (в) шаблон має `modalities` з `MODALITY_TEXT` і `MODALITY_IMAGE`, `filterConfig` — той самий, що в (а),
  `multiLanguageDetection` — увімкнено;
- `sanitizeUserPrompt` з малюнком дає `invocationResult` не `FAILURE` (`SUCCESS` чи `PARTIAL`).

## Повернути

Вивід (а), (б) і (в) повністю (у них немає секретів) і кожну відмову з текстом Google.
