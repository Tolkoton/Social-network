# Спільні домовленості

## Розклад
`src/vitryny/` — продукт; `ops/` — оператор і `vn`, в образ не йде; `vitryny` не імпортує `ops`. Шари згори вниз (`.importlinter`): `web` → `mcp | pages | jobs` → `auth : workshop : cards : search : meet : rep` → `guard : human : retrieval : settings : vocab` → `log` → `out : store` → `base` (`|` — незалежні, `:` — ні). Міграції — `store/migrations/NNNN_назва.sql`. Замок 3: `vitryny.human.read` прямо імпортують лише `pages` і `human`.

## Номери (`base/ids.py`)
Префікс і 12 випадкових цифр, перша не 0: вітрина `a-`, картка `c-`, запит `r-`, програма agent `k-`, формула `f-`, група «інше» `g-`, текст людини `h-` (не для agent). Ідея — порядкове ціле. Token, код, разова адреса — 32 байти base64url; у базі — sha256.

## Журнал (`log`)
`event`: `seq`, `at` (час сервера), `type` (`log/types.py`), `showcase`, `refs` text[] (номери сервера), `codes` text[], `nums` jsonb (ціле чи так/ні), `prev`, `hash` = sha256 JSON `[seq, at, type, showcase, refs, codes, nums, prev]`; `prev` першого — 64 нулі. Пише лише `log.append(tx, …)` у транзакції зміни під `pg_advisory_xact_lock(1)`; UPDATE, DELETE, TRUNCATE відкидає trigger. Подія несе все для відтворення: нова таблиця стану — доповнити `ops/replay.py`, `vn log replay` — «збіг».

## Вихід (`out`)
Усе для agent — з `out`: `Code`, `Label` (наша назва коду), `Num` (ціле в lo..hi), `Flag`, `Id`, `Link` (від `BASE_URL`), `Day`, `Moment`, `Fixed` (`out/texts.py`; речення ідеї — `out/sentence.py`), `Echo` (значення програми, яке протокол велить повернути їй самій: `id` JSON-RPC, далі `redirect_uris` і `state`; canary знає ці місця як виняток), `Encoded` (запис `out` рядком JSON — блок `text` у MCP). Ключі записів — назви наших полів `[a-z][a-z0-9_]`, camelCase — лише ключі протоколів із переліку в `out/encode.py`. `encode()` відкидає `str`; JSON віддає лише `out/encode.json_response`. Помилка — `Refusal` → `refusal_record`, назва поля в записі — `FieldName`. `out` бази не читає: `Code`, `Label` видає `vocab`.

## Вхід і помилка
Схема tool — `additionalProperties: false`; рядок — код, номер сервера або `words` (`card_publish`, `idea_add`). Помилка: `{"error": {"code": ІМЕННИК, "field": НАШЕ_ПОЛЕ|null}}`, у MCP ще `isError`. Коди `out/errors.py`: `field` (невідоме поле), `type`, `range`, `length`, `code`, `absence`, `ownership`, `state`, `limit`, `repetition`, `closure`, `token`, `rejection`, `format`, `size`, `fault`. OAuth — коди RFC без опису.

## MCP
Власний мінімальний обробник JSON-RPC 2.0 (`mcp/rpc.py`), не SDK `mcp`. Прочитано `mcp` 2.4.1 (2026-12-27): 2026-07-28 тримає, але відповіді й помилки складає сам через `json.dumps` повз `out`, у «Method not found» кладе в `data` назву методу, що прийшла, 405 віддає без тіла, а з 2026-07-28 відкидає запит без `MCP-Protocol-Version`, — провести все через `out` не дає. `/mcp` (`mcp/server.py`) — streamable HTTP без сесій: лише POST з одним запитом, відповідь `application/json`; інший метод — 405 `absence`. Версії: `2026-07-28`, `2025-11-25`, `2025-06-18`; заголовок поза ними — 400, без заголовка — приймає. Розбір і не той запит — 400, невідомий метод і параметри — помилка JSON-RPC зі сталим кодом і `Fixed`. Без token — лише `tools/call` для tool з `without_token` (`about`), решта — 401 з `WWW-Authenticate: Bearer resource_metadata="BASE_URL/.well-known/oauth-protected-resource/mcp"`. Tool — `mcp/registry.py` (назва й опис `Fixed`, `inputs.Schema`, обробник → запис `out`); замок 1 — `mcp/inputs.py` до обробника. На кожен виклик — рядок JSON у stdout: `method`, `tool` (наші, інакше null), `program`, `status`.

## Налаштування
`lever` (код `v.…`, тема `w.…` чи без, `lo`, `hi`), `setting` (важіль, версія, значення, хто, ідея, час). Стартові числа — лише `settings/start.py`, читання — `settings.value(tx, код)`; зміна й повернення — нова версія і `setting.changed`.

## Середовище
`base/config.py` читає лише змінні середовища (`BASE_URL`, `DATABASE_URL`, `REGION=europe-west3`, `ARMOR_IMAGE_LOCATION=eu`, …); значення — `deploy/local.toml`, `deploy/dev.toml`; таємне й програмні passkey — `.cache/vn/ПРОФІЛЬ/`. До Google `vn` іде як `vitryny-ops` (impersonation, без ключів), gcloud не міняє.

## `vn`
`--at local|dev`; local сам піднімає `create_app`. `about`, `serve`, `call МЕТОД ШЛЯХ [--param k=v …] [--page ІМ'Я] [--find РЯДОК]` (`--param`: GET — рядок запиту, POST — форма), `mcp TOOL 'JSON' [--as ІМ'Я]` і `mcp --method М 'JSON'` (статус HTTP, `WWW-Authenticate`, тіло), `login`, `db`, `log tail|verify|replay`, `canary`, `smoke`, `local backdate` (лише local, подія `ops.backdated`); нову підкоманду картка дописує сюди. Друкує коди, числа, номери; з HTML — лише «знайдено» чи «немає» за `--find`. Аргументи без ; & | > < $( і зворотної лапки. `board try` ділить команду на слова наново: аргумент із лапками чи пробілом — лише коли вся команда в подвійних лапках: python3 -m board try -- "uv run vn mcp about '{\"a\":1}'".

## Правила
Тестів, fake, mock, stub, файлів test_* і тек tests/ немає. Хмари не міняти — запит Сонькові `deploy/NNN-назва.md` (команди, успіх, що повернути, чиї слова). Продукт, гроші, незворотне, доступ — передумова з `board ask --blocks`; бракує тексту, переліку чи числа — чернетка в `Docs/` на одне «так». Відповіді — `Docs/answers.md` (дата, дослівно), справжні запуски — `Docs/facts.md`. Слова сторінок — лише погоджені, `pages/words.py`. Нова tool чи поле — `vn canary` зелений. У `src/vitryny/vocab/data` і `settings/start.py` — лише коди й числа з Docs чи погоджених чернеток, жодних пробних: після push вони йдуть на dev, а код не перейменовується. Local і dev ділять ресурси Google проєкту dev, тож результати Agent Retrieval завжди звіряти з власною базою й пропускати номери, яких у ній немає.
