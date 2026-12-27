# Справжні запуски

Рядок: дата — команда — що відповів сервер чи сервіс.

- 2026-12-27 — `uv run vn call GET /.well-known/oauth-protected-resource` (і `/.well-known/oauth-protected-resource/mcp`) — код 200, `application/json`, `{"resource":"http://localhost:8765/mcp","authorization_servers":["http://localhost:8765"],"bearer_methods_supported":["header"]}`.
- 2026-12-27 — `uv run vn call GET /zq7mark --find zq7mark` — код 404, `{"error":{"code":"absence","field":null}}`, zq7mark: немає (і з фоновим сервером, і з `vn serve`; у виводі `vn serve` мітки теж немає).
- 2026-12-27 — `uv run vn call POST /.well-known/oauth-protected-resource --param a=zq7mark --find zq7mark` — код 405, `{"error":{"code":"absence","field":null}}`, zq7mark: немає.
- 2026-12-27 — `uv run mypy` з пробним `encode("zq7mark")` і `encode({"resource": "zq7mark"})` — дві помилки `arg-type`/`dict-item`; пробний файл прибрано.
- 2026-12-27 — `uv run vn mcp about '{}'` — код 200, `structuredContent` `{"server":"0.1.0","vocab":0}`, той самий запис у блоці `text`; вихід 0.
- 2026-12-27 — `uv run vn mcp about '{"zq7mark":1}'` — код 200, `isError: true`, `{"error":{"code":"field","field":null}}`, zq7mark у відповіді й рядку сервера немає.
- 2026-12-27 — `uv run vn mcp --method initialize '{}'` — код 401, `WWW-Authenticate: Bearer resource_metadata="http://localhost:8765/.well-known/oauth-protected-resource/mcp"`, `{"error":{"code":"token","field":null}}`.
- 2026-12-27 — curl на `vn serve` `/mcp`: `id` `"zq7mark!"` і `true` — 400 `-32600` з `id: null`; тіло `zq7mark{` — 400 `-32700`; масив — 400 `-32600`; метод і tool `zq7mark` без token — 401, у рядку сервера `method`/`tool` null; `MCP-Protocol-Version: zq7mark` — 400; повідомлення без `id` для `about` — 202 без тіла; `GET /mcp` — 405 `absence`. Мітки zq7mark у відповідях і виводі сервера немає.
- 2026-12-27 — `uv run vn about --ready --at dev` до запиту 002 — «облікові дані не vitryny-ops: 404 NOT_FOUND: Not found; Gaia id not found for email vitryny-ops@vitryny-dev-481925.iam.gserviceaccount.com», код 1; до інших сервісів не звертався. ADC сервера — metadata server, `sonny-subscriber@pocket-lawyer-431614.iam.gserviceaccount.com`.
- 2026-12-27 — `uv run vn db status` — `PostgreSQL: 16.16`, `база: vitryny`, адреса ХОСТ:5432/vitryny з `.env`, застосовані: немає, нові: 0001, змінені: немає; пароля у виводі немає, `.env` не відкривали.
- 2026-12-27 — `uv run vn db migrate` — «застосовано: 0001»; вдруге — «нового немає»; `vn db status` далі — застосовані: 0001, нові: немає. 0001 (`schema_migration`) — уже в єдиній базі мережі.
- 2026-12-27 — `uv run vn db migrate` — «застосовано: 0002» (таблиця `event` і trigger) і в тій самій транзакції подія `ops.migrated`; `vn db status` далі — застосовані: 0001, 0002, нові: немає.
- 2026-12-27 — `uv run vn log tail` — `1 2026-12-27T08:50:38.109755+00:00 ops.migrated — — — {"migration":2} 000…000 (64 нулі) 8f5a5697d0cf1d5227b363a72ebc5eacf2b56150efc7b1210a05653013282038`. Перший рядок журналу єдиної бази мережі: формат `hash` відтепер не міняється.
- 2026-12-27 — `uv run vn log verify` — «рядків: 1», «ланцюжок цілий», «UPDATE відкинуто» (trigger, `RaiseException`), вихід 0.
